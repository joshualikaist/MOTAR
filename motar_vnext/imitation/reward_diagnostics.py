"""Read-only PPO reward accounting. Ground truth here never enters actor observations."""
import numpy as np


def reward_diagnostics(tape, gamma=0.99):
    if not np.isfinite(gamma) or not 0 < gamma <= 1:
        raise ValueError('invalid reward discount')
    rewards = np.asarray(tape['rewards'], dtype=np.float64)
    alive = np.asarray(tape['valid_alive'], dtype=bool)
    if rewards.ndim != 2 or alive.shape != rewards.shape:
        raise ValueError('invalid reward tape shape')
    valid = ~np.asarray(tape['prior_route_excluded'], dtype=bool)
    if valid.shape != (rewards.shape[1],) or not valid.any():
        raise ValueError('no valid episodes')
    terms = {k[len('reward_term_'):]: np.asarray(v, dtype=np.float64)
             for k, v in tape.items() if k.startswith('reward_term_')}
    if not terms or any(v.shape != rewards.shape for v in terms.values()):
        raise ValueError('missing or malformed reward terms')
    if not np.isfinite(rewards[alive]).all() or any(not np.isfinite(v[alive]).all() for v in terms.values()):
        raise ValueError('nonfinite live reward')
    if not np.allclose(sum(terms.values())[alive], rewards[alive], rtol=1e-5, atol=2e-6):
        raise ValueError('reward terms do not sum to total')
    discount = gamma ** np.arange(rewards.shape[0], dtype=np.float64)[:, None]
    sums = {k: np.where(alive, v, 0).sum(0) for k, v in terms.items()}
    returns = np.where(alive, rewards, 0).sum(0)
    discounted = (np.where(alive, rewards, 0) * discount).sum(0)
    means = {k: float(v[valid].mean()) for k, v in sums.items()}
    means.update(episode_return=float(returns[valid].mean()),
                 discounted_return=float(discounted[valid].mean()))
    return dict(gamma=gamma, valid_episodes=int(valid.sum()), terms_sum_matches_total=True,
                means=means, per_env_terms={k: v.tolist() for k, v in sums.items()},
                per_env_return=returns.tolist(), per_env_discounted_return=discounted.tolist(),
                scope='Excluded routes masked; discount begins at episode step zero; not a success metric')
