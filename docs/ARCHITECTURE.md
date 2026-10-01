# Architecture

## Physics

The physics layer is a forward model:

physical parameters -> simulator -> physical history

It must not know whether an outcome is desirable for Aethel or any other story.

Backends may be:
- analytic screening calculations;
- VPLanet;
- MESA-derived stellar tracks;
- REBOUND / REBOUNDx;
- climate models;
- interior-structure models.

A backend must record model/engine version and assumptions in its output metadata.

## Fitting

The fitting layer solves a different problem:

requirements -> parameter search -> repeated simulator calls -> feasible solutions

Requirements evaluate simulator outputs. They never modify equations or inject story logic into a physical backend.

## Fidelity

Analytic screening is deliberately low fidelity. It exists to:
- validate architecture;
- cheaply reject impossible regions;
- provide sanity checks against external engines.

Scientific conclusions should ultimately be based on the highest-fidelity appropriate engine and cross-checked where practical.

## Aethel

Aethel is the first fitting problem, not a special case inside the physics library.

This means IrrimPhysics can simulate arbitrary physical worlds while the Aethel problem supplies external requirements such as target gravity, orbital history, and habitable epochs.
