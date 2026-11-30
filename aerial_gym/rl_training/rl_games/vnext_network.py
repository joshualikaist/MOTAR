"""vNext C-plan actor network ("vnext_c"; Isaac port stage 3, docs/evidence/vnext_2026-11-30/07_isaac_port_plan.md).

Input = the flat actor observation of motar_vnext/obs_builder.py (pack_actor order, dimensions from its schema constants):
    actor_map [2, 32, 32] (occupied, unknown) | actor_belief [1, 32, 32] | actor_vec [ACTOR_VEC_DIM]
Encoders: a small CNN on the map crop (32 -> 16 -> 8, 128-D), a smaller CNN on the belief crop (32 -> 16 -> 8, 64-D),
an MLP on the vector (64-D); fused by a [256, 128] ELU MLP into the action mean (4: vx_H, vy_H, unused vz, yaw rate).
About 0.45 M parameters (tests/test_vnext_isaac_wrapper.py pins the range 0.30-0.60 M).

Action distribution: the model (YAML params.model.name) is navrl_squashed_gaussian (navrl_action_models.py), a tanh-
squashed Gaussian whose per-axis standard deviation is fixed by NAVRL_ACTION_STD (tools/train_vnext_c.sh: x, y 0.30 <=
0.35; the sigma parameter below exists for the rl_games interface and is ignored by that model). The mean head starts
near zero (orthogonal init, gain 0.01), so the initial policy hovers with exploration noise.

Critic: the YAML's central_value_config uses rl_games' built-in actor_critic MLP on the 1,068-D compact critic state
(obs_builder.CRITIC_DIM); the value head here is the actor-side value of rl_games' interface and is not used for
advantages when the central value is on.

Rotations and crops are done in the environment (element-wise, TF32-safe); this network only sees the finished crops.
"""
import torch
import torch.nn as nn

from rl_games.algos_torch.network_builder import NetworkBuilder

from motar_vnext import obs_builder as OB

MAP_SHAPE = tuple(OB.ACTOR_MAP_SHAPE)          # (2, 32, 32)
BELIEF_SHAPE = tuple(OB.ACTOR_BELIEF_SHAPE)    # (1, 32, 32)
VEC_DIM = int(OB.ACTOR_VEC_DIM)
FLAT_DIM = int(OB.ACTOR_FLAT_DIM)
MAP_EMBED, BELIEF_EMBED, VEC_EMBED = 128, 64, 64
FUSE_UNITS = (256, 128)


def _conv_out(n, stride_layers):
    for _ in range(stride_layers):
        n = (n + 2 * 1 - 3) // 2 + 1
    return n


class VNextCBuilder(NetworkBuilder):
    def __init__(self, **kwargs):
        NetworkBuilder.__init__(self)

    def load(self, params):
        self.params = params

    def build(self, name, **kwargs):
        return VNextCBuilder.Network(self.params, **kwargs)

    class Network(NetworkBuilder.BaseNetwork):
        def __init__(self, params, **kwargs):
            actions_num = kwargs.pop("actions_num")
            input_shape = kwargs.pop("input_shape")
            self.num_seqs = kwargs.pop("num_seqs", 1)
            value_size = kwargs.pop("value_size", 1)
            NetworkBuilder.BaseNetwork.__init__(self)
            if int(input_shape[0]) != FLAT_DIM:
                raise ValueError("vnext_c expects the obs_builder actor dim %d (map %s, belief %s, vector %d), got %d"
                                 % (FLAT_DIM, MAP_SHAPE, BELIEF_SHAPE, VEC_DIM, int(input_shape[0])))
            mc, mh, mw = MAP_SHAPE
            bc, bh, bw = BELIEF_SHAPE
            mh2, mw2 = _conv_out(mh, 2), _conv_out(mw, 2)
            bh2, bw2 = _conv_out(bh, 2), _conv_out(bw, 2)
            self.map_cnn = nn.Sequential(
                nn.Conv2d(mc, 16, kernel_size=3, padding=1), nn.ELU(),
                nn.Conv2d(16, 32, kernel_size=3, stride=2, padding=1), nn.ELU(),
                nn.Conv2d(32, 32, kernel_size=3, stride=2, padding=1), nn.ELU(),
                nn.Flatten(), nn.Linear(32 * mh2 * mw2, MAP_EMBED), nn.LayerNorm(MAP_EMBED))
            self.belief_cnn = nn.Sequential(
                nn.Conv2d(bc, 8, kernel_size=3, stride=2, padding=1), nn.ELU(),
                nn.Conv2d(8, 16, kernel_size=3, stride=2, padding=1), nn.ELU(),
                nn.Flatten(), nn.Linear(16 * bh2 * bw2, BELIEF_EMBED), nn.LayerNorm(BELIEF_EMBED))
            self.vec_mlp = nn.Sequential(nn.Linear(VEC_DIM, VEC_EMBED), nn.ELU())
            layers, d = [], MAP_EMBED + BELIEF_EMBED + VEC_EMBED
            for units in FUSE_UNITS:
                layers += [nn.Linear(d, units), nn.ELU()]
                d = units
            self.fuse = nn.Sequential(*layers)
            self.mu = nn.Linear(d, actions_num)
            self.value = nn.Linear(d, value_size)
            self.sigma = nn.Parameter(torch.zeros(actions_num, dtype=torch.float32), requires_grad=True)
            nn.init.orthogonal_(self.mu.weight, 0.01)
            nn.init.constant_(self.mu.bias, 0.0)

        def is_rnn(self):
            return False

        def get_default_rnn_state(self):
            return None

        def split(self, obs):
            n = obs.shape[0]
            a = MAP_SHAPE[0] * MAP_SHAPE[1] * MAP_SHAPE[2]
            b = a + BELIEF_SHAPE[0] * BELIEF_SHAPE[1] * BELIEF_SHAPE[2]
            return (obs[:, :a].reshape(n, *MAP_SHAPE), obs[:, a:b].reshape(n, *BELIEF_SHAPE), obs[:, b:])

        def forward(self, obs_dict):
            m, bel, vec = self.split(obs_dict["obs"])
            h = self.fuse(torch.cat([self.map_cnn(m), self.belief_cnn(bel), self.vec_mlp(vec)], dim=1))
            mu = self.mu(h)
            return mu, mu * 0 + self.sigma, self.value(h), None


def parameter_count(module) -> int:
    return sum(p.numel() for p in module.parameters())
