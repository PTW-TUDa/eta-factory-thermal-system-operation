# ETA Factory Thermal System Operation

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.17399210.svg)](https://doi.org/10.5281/zenodo.17399210)

**ETA Factory Thermal System Operation (EFTSO)** supports the development, simulation, benchmarking, and simulation-to-real transfer of control strategies for industrial thermal energy systems. It includes two use cases from the ETA Research Factory.

The paper introducing EFTSO is [*Real-world benchmarking of control strategies in an industrial energy system*](https://doi.org/10.1016/j.adapen.2026.100300) (Lademann et al., 2026).

## Documentation

The documentation sources are in [docs/](docs/index.md). The default branch (`development`) pipeline publishes the site to GitLab Pages. Project members can find its private URL under **Deploy > Pages** in GitLab. For merge request changes, open the `docs-build` job's **Docs preview** artifact in the merge request pipeline.

## Installation

Install [Poetry](https://python-poetry.org/docs/#installation), then run `poetry sync` from the repository root. See [Installation](docs/installation.md) for dependencies and scenario data, and [Getting Started](docs/getting-started.md) to run an experiment.

## Citing This Work

See [CITATION.cff](CITATION.cff) for information on how to cite this repository.

The authors further acknowledge contributions to this repository by:

- Giovanna Bottini Ehrmann Fusco
- Jonas Klingelhoefer
