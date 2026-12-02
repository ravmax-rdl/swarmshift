---
title: Swarmshift API
sdk: docker
app_port: 7860
license: apache-2.0
short_description: Replay API for the Swarmshift warehouse simulation
---

# Swarmshift API

Runs and serves simulated warehouse shifts for the Swarmshift replay viewer:

- `GET /api/health`, `GET /api/runs` and `GET /api/runs/{id}` list and return run logs;
- `GET /api/options` lists the scenarios, policies and parameter bounds a run may use;
- `POST /api/runs` queues a new run (scenario, policy, seed, order volume) and returns a
  job; `GET /api/jobs/{id}` reports it until its log is ready.

Deployed from [ravmax-rdl/swarmshift](https://github.com/ravmax-rdl/swarmshift) by GitHub
Actions. Every number is from a simulation with synthetic data.
