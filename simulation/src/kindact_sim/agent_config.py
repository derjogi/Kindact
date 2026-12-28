"""Population weights and the schedule for new arrivals."""
from dataclasses import asdict, dataclass, field
import json
from math import fsum, isfinite
from pathlib import Path

from kindact_sim.types import AgentType

CONFIGS_DIR = Path(__file__).resolve().parents[2] / "agent_configs"
DEFAULT_POPULATION_MIX = {
    AgentType.CONTRIBUTOR.value: .60, AgentType.MERCHANT.value: .15,
    AgentType.SPECULATOR.value: .10, AgentType.IMPACT_BUYER.value: .05,
    AgentType.FRAUDSTER.value: .05, AgentType.PANICKER.value: .05,
}


def normalise(weights: dict[str, float]) -> dict[str, float]:
    if not isinstance(weights, dict) or weights.keys() - DEFAULT_POPULATION_MIX.keys():
        raise ValueError("Unknown agent type in population mix")
    if any(type(w) not in (int, float) or not isfinite(w) or w < 0 for w in weights.values()):
        raise ValueError("Agent weights must be finite and non-negative")
    total = fsum(weights.values())
    if not total:
        raise ValueError("At least one agent weight must be positive in each mix")
    # Canonical ordering avoids different draws across Python hash seeds.
    return {k: weights[k] / total for k in DEFAULT_POPULATION_MIX if k in weights}


def local_path(directory: Path, filename: str, suffix: str) -> Path:
    path = directory / filename
    if (path.name != filename or path.suffix != suffix or not path.stem.strip()
            or '\\' in filename or path.is_symlink()):
        raise ValueError(f"Use a local {suffix} filename without folder names")
    return path


@dataclass
class AgentConfig:
    name: str = "default"
    population_mix: dict[str, float] = field(default_factory=lambda: dict(DEFAULT_POPULATION_MIX))
    flux_schedule: list[dict] = field(default_factory=list)
    disable_purchases: bool = False

    def __post_init__(self):
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("Give this agent configuration a name")
        if not isinstance(self.disable_purchases, bool):
            raise ValueError("disable_purchases must be a boolean")
        self.population_mix = normalise(self.population_mix)
        entries = {}
        if not isinstance(self.flux_schedule, list):
            raise ValueError("Inflow schedule must be a list")
        for entry in self.flux_schedule:
            if not isinstance(entry, dict) or set(entry) != {'month', 'weights'}:
                raise ValueError("Each inflow entry requires a month and weights")
            month = entry['month']
            if type(month) is not int or month < 0 or month in entries:
                raise ValueError("Use distinct non-negative integer months for inflow")
            entries[month] = normalise(entry['weights'])
        self.flux_schedule = [dict(month=m, weights=entries[m]) for m in sorted(entries)]

    def get_inflow_weights(self, timestep: int) -> dict[str, float]:
        """Interpolate normalised mixes, extending the endpoint values."""
        schedule = self.flux_schedule
        if not schedule:
            return dict(self.population_mix)
        if timestep <= schedule[0]['month']:
            return dict(schedule[0]['weights'])
        for lo, hi in zip(schedule, schedule[1:]):
            if timestep <= hi['month']:
                part = (timestep - lo['month']) / (hi['month'] - lo['month'])
                return {k: (1-part)*lo['weights'].get(k, 0.) + part*hi['weights'].get(k, 0.)
                        for k in DEFAULT_POPULATION_MIX}
        return dict(schedule[-1]['weights'])

    def save(self, filename: str | None = None) -> Path:
        CONFIGS_DIR.mkdir(parents=True, exist_ok=True)
        path = local_path(CONFIGS_DIR, filename or f"{self.name}.json", ".json")
        path.write_text(json.dumps(asdict(self), indent=2, allow_nan=False), encoding="utf-8")
        return path

    @classmethod
    def load(cls, filename: str) -> "AgentConfig":
        data = json.loads(local_path(CONFIGS_DIR, filename, ".json").read_text(encoding="utf-8"))
        return cls(**data)

    @classmethod
    def list_saved(cls) -> list[str]:
        return sorted(p.name for p in CONFIGS_DIR.glob("*.json") if p.is_file() and not p.is_symlink())
