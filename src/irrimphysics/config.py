from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator


class PlanetConfig(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    mass_earth: float = Field(gt=0)
    radius_earth: float = Field(gt=0)
    initial_semimajor_axis_au: float = Field(gt=0)
    eccentricity: float = Field(default=0.0, ge=0.0, lt=1.0)
    rotation_period_days: float = Field(gt=0)
    obliquity_deg: float = Field(default=0.0, ge=0.0, le=180.0)
    water_mass_fraction: float = Field(default=0.0, ge=0.0, lt=1.0)


class StarConfig(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    initial_mass_solar: float = Field(gt=0)
    mesa_track: str
    minimum_track_age_years: float = Field(default=1e6, ge=0)


class AtmosphereConfig(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    surface_pressure_bar: float = Field(gt=0)
    dry_vmr: dict[str, float]

    @model_validator(mode="after")
    def validate_vmr(self):
        if not self.dry_vmr:
            raise ValueError("dry_vmr must not be empty")
        if any(v < 0 for v in self.dry_vmr.values()):
            raise ValueError("dry_vmr values must be non-negative")
        total = sum(self.dry_vmr.values())
        if abs(total - 1.0) > 1e-6:
            raise ValueError(f"dry_vmr must sum to 1, got {total}")
        return self

    def partial_pressure_bar(self, species: str) -> float:
        return self.surface_pressure_bar * self.dry_vmr.get(species, 0.0)


class InteriorConfig(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    radionuclide_abundance_earth_per_rock_mass: float = Field(default=1.0, ge=0)
    total_iron_weight_fraction_percent: float | None = Field(default=None, gt=0, lt=100)
    initial_mantle_temperature_k: float = Field(gt=0)
    initial_core_temperature_k: float = Field(gt=0)
    mantle_viscosity_activation: float = Field(gt=0)
    output_interval_years: float = Field(default=1e7, gt=0)


class OceanIceConfig(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    frozen_albedo: float = Field(ge=0, le=1)
    basal_melting_temperature_k: float = Field(gt=0)
    water_density_kg_m3: float = Field(gt=0)
    high_pressure_ice_screen_gpa: float = Field(gt=0)
    ice_conductivity_coefficient_w_m: float = Field(gt=0)


class MoonConfig(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    enabled: bool = False
    mass_earth: float | None = Field(default=None, gt=0)
    semimajor_axis_km: float | None = Field(default=None, gt=0)
    eccentricity: float = Field(default=0, ge=0, lt=1)

    @model_validator(mode="after")
    def validate_enabled(self):
        if self.enabled and (self.mass_earth is None or self.semimajor_axis_km is None):
            raise ValueError("enabled moon requires mass_earth and semimajor_axis_km")
        return self


class ExoPlaSimConfig(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    resolution: str = "T21"
    layers: int = Field(default=10, gt=0)
    ncpus: int = Field(default=4, gt=0)
    min_years: int = Field(default=30, gt=0)
    max_years: int = Field(default=80, gt=0)
    balance_threshold: float = Field(default=5e-4, gt=0)


class AgniConfig(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    initial_h2o_vmr: float = Field(default=0.01, ge=0, lt=1)
    surface_albedo: float = Field(default=0.07, ge=0, le=1)
    num_levels: int = Field(default=44, gt=1)


class ClimateConfig(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    preferred_engine: Literal["none", "exoplasim", "agni"] = "exoplasim"
    epoch_flux_targets_earth: list[float] = Field(default_factory=lambda: [0.5, 1.0, 1.5])
    epoch_deduplication_years: float = Field(default=1e6, ge=0)
    exoplasim: ExoPlaSimConfig = Field(default_factory=ExoPlaSimConfig)
    agni: AgniConfig = Field(default_factory=AgniConfig)


class ExecutionConfig(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    output_root: str = "outputs/aethel"
    update_engines_to_latest: Literal[False] = False


class ScenarioConfig(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    name: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
    planet: PlanetConfig
    star: StarConfig
    atmosphere: AtmosphereConfig
    interior: InteriorConfig
    ocean_ice: OceanIceConfig
    moon: MoonConfig = Field(default_factory=MoonConfig)
    climate: ClimateConfig = Field(default_factory=ClimateConfig)
    execution: ExecutionConfig = Field(default_factory=ExecutionConfig)


def load_scenario(path: str | Path) -> ScenarioConfig:
    path = Path(path)
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return ScenarioConfig.model_validate(data)


def resolve_repo_path(value: str | Path, repo_root: str | Path | None = None) -> Path:
    p = Path(value)
    if p.is_absolute():
        return p
    root = Path(repo_root) if repo_root is not None else Path.cwd()
    return (root / p).resolve()
