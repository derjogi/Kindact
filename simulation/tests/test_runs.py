"""Long-horizon reward dynamics under an identical initial population."""
import pytest

from kindact_sim.agent_config import AgentConfig
from kindact_sim.run import run_simulation


def test_reward_incentives_over_ten_years():
    def simulate(**settings):
        return run_simulation('bootstrap', seed=42, agent_config=AgentConfig.load('pessimistic.json'),
                              timesteps=120, compact=True, param_overrides=settings)

    baseline = simulate()
    unchecked = simulate(reward_pressure=.03, commons_internalization=0.)
    restrained = simulate(reward_pressure=.03, commons_internalization=.9)
    assert (baseline.reward_multiplier == 1).all()
    assert unchecked.reward_multiplier.iloc[11] == pytest.approx(1.03**12)
    assert unchecked.reward_multiplier.iloc[-1] == 10
    assert 1 <= restrained.reward_multiplier.iloc[-1] < unchecked.reward_multiplier.iloc[-1]
    assert unchecked.total_minted.iloc[-1] > restrained.total_minted.iloc[-1]
