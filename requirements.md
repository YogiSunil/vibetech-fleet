# ACS 3220 — Final Project Requirements

## Project Information

- Project: VibeTech Fleet
- Student: Sunil Nath
- Course: ACS 3220 — Docker, DevOps, and Deployments
- Repository: https://github.com/YogiSunil/vibetech-fleet
- Proposed website: https://fleet.myvibetech.com

## Project Requirements

| Category | Requirement | Status / evidence |
|---|---|---|
| Docker | Include Dockerfile and docker-compose.yml in the repository | Implemented; see repository root. |
| Docker | Verify successful Docker and Docker Compose builds | Local isolated Compose builds passed. Hosted CI #2 passed builds, migrations, health checks, and seven browser suites; final PDF print-popup test timed out. Its assertion is corrected locally; hosted rerun pending. |
| CI | Run backend, frontend, Docker, and browser checks on GitHub Actions | Hosted CI #2: backend (358 tests) and frontend (121 tests) passed; Docker/browser failed only at final PDF print-popup load-state wait. Corrected test passes locally; hosted rerun pending. |
| Deployment | Deploy through CapRover using a personal domain | Pending production deployment. |
| Deployment | Configure external uptime monitoring using Uptime Kuma or an equivalent service | Pending production setup. |
| Documentation | Include build and website monitoring badges in README | Dynamic CI badge implemented; latest hosted run failed at final browser test; corrected hosted result pending; monitoring badge pending. |
| Documentation | Document container build and startup instructions in README | Documented; local verification is tracked separately from production deployment. |

## Deliverables

- [ ] Technical blog post completed.
- [ ] Blog post link submitted through Gradescope.
- [ ] GitHub repository completed.
- [ ] GitHub repository link submitted through Gradescope.

## Submission

Gradescope: https://www.gradescope.com/courses/295888

Deadline: Last day of class at 11:59 PM.

## Deployment Note

CapRover remains the required deployment platform unless the instructor explicitly approves an alternative.

## Progress Tracking

Status distinguishes implementation, local verification, hosted GitHub Actions
verification, and production deployment. Requirements remain pending at the
stage for which evidence is not yet available; a local pass is not a hosted CI
or production deployment result.

## Official Assignment

https://github.com/Tech-at-DU/ACS-3220-Docker-DevOps-Deployments/blob/master/Projects/FinalProject.md