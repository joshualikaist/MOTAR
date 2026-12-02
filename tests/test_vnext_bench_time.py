"""Integer episode durations must retain fractional terminal timestamps."""
import unittest
import torch
from motar_vnext import bench as B, outcome_reward as O


class BenchTimeTest(unittest.TestCase):
    def test_integer_and_float_duration_keep_same_fractional_end_time(self):
        previous = torch.get_num_threads()
        torch.set_num_threads(1)
        try:
            outputs=[]
            for duration in (1,1.0):
                cfg=B.BenchConfig(num_envs=1,num_bars=1,seed=503,episode_s=duration,
                                  behaviour='hover',hidden='any',target_motion='static',moving_obstacles=0,
                                  target_dist_range=(8.,9.),target_quad=False,sky_false_p=0.)
                out=B.run_batch(cfg,filter_level='OFF',max_steps=2)
                self.assertEqual(int(out['outcome'][0]),O.TIMEOUT)
                self.assertEqual(int(out['alive_steps'][0]),2)
                self.assertTrue(torch.is_floating_point(out['t_end']))
                self.assertAlmostEqual(float(out['t_end'][0]),.2,places=6)
                outputs.append(out)
            for key in ('outcome','t_end','min_tdist','min_clear','t_first_det'):
                torch.testing.assert_close(outputs[0][key],outputs[1][key],equal_nan=True)
        finally:
            torch.set_num_threads(previous)


if __name__=='__main__':unittest.main()
