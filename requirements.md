# ACS 3220 — Final Project Requirements

- Project: VibeTech Fleet
- Course: ACS 3220 — Docker, DevOps, and Deployments
- Application: https://fleet.myvibetech.com

## Original project requirements

The requirements below summarize the [official final-project rubric](https://github.com/Tech-at-DU/ACS-3220-Docker-DevOps-Deployments/blob/master/Projects/FinalProject.md).
Checks indicate evidence observed as of December 10, 2026; they are not claims
that a Gradescope submission has been made.

| Category | Requirement | ✅ | Evidence |
|---|---|:---:|---|
| Docker | Provide Dockerfile and Compose configuration | ✅ | Both are in the repository root. |
| Docker | Build the Docker and Compose setup successfully | ✅ | [Hosted CI run 48477148421](https://github.com/YogiSunil/vibetech-fleet/actions/runs/48477148421) built and tested the Compose stack successfully on commit `9f93e17`. |
| Deployment | Deploy with CapRover on an owned domain | ✅ | `https://fleet.myvibetech.com` and the production health endpoints responded successfully; the operator reports Azure and CapRover deployment. |
| Deployment | Monitor availability with a health-check service | ✅ | Operator reports UptimeRobot monitor `804986172`, checked every five minutes. The independent website-status badge also queries the public health endpoint. |
| Docs | Show build and website-monitoring badges in the README | ✅ | The CI and independent website-status badges both returned successful live responses. A badge sourced from UptimeRobot itself remains outstanding. |
| Docs | Document container build and run steps | ✅ | See the README local-development section and Docker commands. |

The cited CI result covers commit `9f93e17`; later changes require a subsequent
hosted run. The UptimeRobot monitor itself was not queried independently because
its public status page was not supplied; its monitor ID alone cannot
authenticate the UptimeRobot badge.

## Deliverables

- [ ] Technical blog post completed.
- [ ] Blog post link submitted through Gradescope.
- [ ] Final repository reviewed, committed, and pushed.
- [ ] GitHub repository link submitted through Gradescope.

Both submissions are due on the last day of class at 11:59 PM; consult the
[official assignment](https://github.com/Tech-at-DU/ACS-3220-Docker-DevOps-Deployments/blob/master/Projects/FinalProject.md)
and [Gradescope](https://www.gradescope.com/courses/295888).
