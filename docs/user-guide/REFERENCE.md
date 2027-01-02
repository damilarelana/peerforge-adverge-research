# PeerForge Adverge — Research — generated reference

Generated from product source by `scripts/user_guide_contract.py`.
Every row names the file and line it came from; no model and no invented
feature is involved. The narrative tutorial is [`index.html`](index.html);
the printable edition is [`user-guide.pdf`](user-guide.pdf) and the
Markdown edition is [`USER-GUIDE.md`](USER-GUIDE.md).

## CLI commands (70)

| Name | Source | Evidence |
| --- | --- | --- |
| `peerforge agent` | `peerforge/agent_cli.py` | — |
| `peerforge agent add` | `peerforge/cli.py` | — |
| `peerforge agent agent` | `peerforge/agent_cli.py:158` | — |
| `peerforge agent assign` | `peerforge/cli.py` | — |
| `peerforge agent decision` | `peerforge/agent_cli.py:217` | — |
| `peerforge agent disable` | `peerforge/cli.py` | — |
| `peerforge agent enable` | `peerforge/cli.py` | — |
| `peerforge agent health` | `peerforge/agent_cli.py:168` | — |
| `peerforge agent hold` | `peerforge/agent_cli.py:222` | — |
| `peerforge agent matrix` | `peerforge/agent_cli.py:163` | — |
| `peerforge agent remove` | `peerforge/agent_cli.py` | — |
| `peerforge agent restore` | `peerforge/agent_cli.py:209` | — |
| `peerforge agent status` | `peerforge/agent_cli.py:192` | — |
| `peerforge agent unassign` | `peerforge/cli.py` | — |
| `peerforge agent withdraw` | `peerforge/agent_cli.py:196` | — |
| `peerforge agent withdraw-global` | `peerforge/agent_cli.py:204` | — |
| `peerforge agent withdrawals` | `peerforge/agent_cli.py:214` | — |
| `peerforge agent workflow` | `peerforge/agent_cli.py:186` | — |
| `peerforge animation` | `peerforge/cli.py` | — |
| `peerforge animation check` | `peerforge/cli.py` | — |
| `peerforge branches` | `peerforge/cli.py` | — |
| `peerforge calibration` | `peerforge/cli.py` | — |
| `peerforge doctor` | `peerforge/cli.py` | — |
| `peerforge grader` | `peerforge/cli.py` | — |
| `peerforge lessons` | `peerforge/cli.py` | — |
| `peerforge literature` | `peerforge/cli.py` | — |
| `peerforge literature check` | `adverge/literature/cli.py` | — |
| `peerforge literature curate` | `adverge/literature/cli.py` | — |
| `peerforge literature list` | `adverge/literature/cli.py` | — |
| `peerforge literature show` | `adverge/literature/cli.py` | — |
| `peerforge literature status` | `adverge/literature/cli.py` | — |
| `peerforge literature validate` | `adverge/literature/cli.py` | — |
| `peerforge matrix` | `peerforge/cli.py` | — |
| `peerforge part311` | `peerforge/cli.py` | — |
| `peerforge provider` | `peerforge/cli.py` | `tests/test_part371_provider_promote.py`, `tests/test_part382_spec.py` |
| `peerforge provider add` | `peerforge/cli.py` | — |
| `peerforge provider bind` | `peerforge/cli.py` | — |
| `peerforge provider delete` | `peerforge/cli.py` | — |
| `peerforge provider discover` | `peerforge/cli.py` | `tests/test_part382_spec.py` |
| `peerforge provider edit` | `peerforge/cli.py` | — |
| `peerforge provider key` | `peerforge/cli.py` | — |
| `peerforge provider list` | `peerforge/cli.py` | — |
| `peerforge provider promote` | `peerforge/cli.py` | `tests/test_part371_provider_promote.py` |
| `peerforge provider routes` | `peerforge/cli.py` | — |
| `peerforge provider select` | `peerforge/cli.py` | — |
| `peerforge provider unbind` | `peerforge/cli.py` | — |
| `peerforge refs` | `peerforge/cli.py` | `tests/test_part342_cli_surfaces.py` |
| `peerforge research` | `peerforge/cli.py` | `tests/test_assurance_gate_cli.py`, `tests/test_part342_cli_surfaces.py`, `tests/test_part365_ask.py` |
| `peerforge research apply` | `adverge/retrieval/cli.py` | — |
| `peerforge research capture-asset` | `adverge/retrieval/cli.py` | — |
| `peerforge research doctor` | `adverge/retrieval/cli.py` | — |
| `peerforge research evidence` | `adverge/retrieval/cli.py` | — |
| `peerforge research export` | `adverge/retrieval/cli.py` | — |
| `peerforge research gui` | `adverge/retrieval/cli.py` | — |
| `peerforge research ingest-asset` | `adverge/retrieval/cli.py` | — |
| `peerforge research list` | `adverge/retrieval/cli.py` | — |
| `peerforge research logs` | `adverge/retrieval/cli.py` | — |
| `peerforge research plan` | `adverge/retrieval/cli.py` | — |
| `peerforge research run` | `adverge/retrieval/cli.py` | `tests/test_assurance_gate_cli.py`, `tests/test_part342_cli_surfaces.py`, `tests/test_part365_ask.py` |
| `peerforge research status` | `adverge/retrieval/cli.py` | `tests/test_sequential_entry.py` |
| `peerforge research steer` | `adverge/retrieval/cli.py` | — |
| `peerforge research stop` | `adverge/retrieval/cli.py` | — |
| `peerforge research tree` | `adverge/retrieval/cli.py` | — |
| `peerforge research version` | `adverge/retrieval/cli.py` | — |
| `peerforge serve` | `peerforge/cli.py` | `tests/test_deb_self_contained.py`, `tests/test_deploy_recipe.py`, `tests/test_part336_packaging.py` |
| `peerforge skills` | `peerforge/cli.py` | — |
| `peerforge specdeck` | `peerforge/cli.py` | — |
| `peerforge strategy` | `peerforge/cli.py` | — |
| `peerforge tui` | `peerforge/cli.py` | — |
| `research` | `peerforge/launcher.py:97` | `tests/config/test_budgets.py`, `tests/observability/test_slo.py`, `tests/property/test_routing_properties.py` |

## API routes (149)

| Name | Source | Evidence |
| --- | --- | --- |
| `GET /api/v3/admission/status` | `gui/backend/main.py:429` | — |
| `GET /api/v3/agent-plan` | `gui/backend/agent_plan_routes.py:224` | `tests/test_agent_plan.py` |
| `GET /api/v3/agents/status` | `gui/backend/agents_routes.py:42` | — |
| `GET /api/v3/architecture/status` | `gui/backend/main.py:551` | — |
| `GET /api/v3/autosim/agent` | `gui/backend/autosim_routes.py:214` | — |
| `GET /api/v3/autosim/status` | `gui/backend/autosim_routes.py:94` | `tests/test_autosim_routes.py` |
| `GET /api/v3/calibration/report` | `gui/backend/main.py:575` | `tests/test_part294_295_sync_cleanup.py` |
| `GET /api/v3/chaos/status` | `gui/backend/main.py:291` | — |
| `GET /api/v3/collab/status` | `gui/backend/main.py:129` | — |
| `GET /api/v3/compaction/status` | `gui/backend/main.py:435` | — |
| `GET /api/v3/connections` | `gui/backend/connections_routes.py:309` | `tests/test_connections_routes.py` |
| `GET /api/v3/data-clean` | `gui/backend/settings_routes.py:256` | — |
| `GET /api/v3/data-clean/actions` | `gui/backend/settings_routes.py:276` | — |
| `GET /api/v3/data-clean/trash` | `gui/backend/settings_routes.py:260` | — |
| `GET /api/v3/deployment/status` | `gui/backend/main.py:378` | `tests/test_deploy_recipe.py`, `tests/test_part495_launcher_spec.py` |
| `GET /api/v3/distributed/status` | `gui/backend/main.py:256` | — |
| `GET /api/v3/docs/status` | `gui/backend/main.py:314` | — |
| `GET /api/v3/dx/status` | `gui/backend/main.py:280` | — |
| `GET /api/v3/identity` | `gui/backend/main.py:878` | `tests/test_part358_vitals.py` |
| `GET /api/v3/integrity/status` | `gui/backend/main.py:442` | `tests/test_part413_harness_trust.py` |
| `GET /api/v3/lessons/stats` | `gui/backend/main.py:583` | `tests/test_part294_295_sync_cleanup.py` |
| `GET /api/v3/literature/citations/list` | `gui/backend/literature_routes.py:118` | `tests/test_literature_routes.py` |
| `GET /api/v3/literature/datasets/list` | `gui/backend/literature_routes.py:167` | `tests/test_literature_routes.py` |
| `GET /api/v3/literature/status` | `gui/backend/literature_routes.py:76` | `tests/test_literature_routes.py` |
| `GET /api/v3/models` | `gui/backend/connections_routes.py:166` | `tests/test_connections_routes.py` |
| `GET /api/v3/observability/status` | `gui/backend/main.py:75` | `tests/test_adverge_tui_matrix.py`, `tests/test_part336_packaging.py` |
| `GET /api/v3/part311/budget` | `gui/backend/main.py:633` | `tests/test_adverge_tui.py`, `tests/test_part311_integration.py` |
| `GET /api/v3/part311/status` | `gui/backend/main.py:628` | `tests/test_part311_integration.py` |
| `GET /api/v3/providers/discover` | `gui/backend/providers_routes.py:373` | `tests/test_adverge_tui_matrix.py`, `tests/test_local_provider_discovery.py`, `tests/test_part382_spec.py` |
| `GET /api/v3/providers/routes` | `gui/backend/providers_routes.py:573` | `tests/test_adverge_tui_matrix.py` |
| `GET /api/v3/providers/status` | `gui/backend/providers_routes.py:214` | — |
| `GET /api/v3/references/citation-graph` | `gui/backend/references_routes.py:332` | `tests/research/test_s2_client.py`, `tests/test_part380_spec.py` |
| `GET /api/v3/references/duplicates` | `gui/backend/references_routes.py:400` | `tests/test_part424_shelf_health.py` |
| `GET /api/v3/references/list` | `gui/backend/references_routes.py:64` | `tests/test_adverge_tui_matrix.py` |
| `GET /api/v3/references/patterns` | `gui/backend/references_routes.py:199` | — |
| `GET /api/v3/references/search/list` | `gui/backend/references_routes.py:239` | — |
| `GET /api/v3/references/stats` | `gui/backend/references_routes.py:76` | — |
| `GET /api/v3/research/facts` | `gui/backend/main.py:715` | `tests/test_part349_surface.py`, `tests/test_part350_panel_honesty.py` |
| `GET /api/v3/research/modes` | `gui/backend/ask_routes.py:407` | `tests/test_adverge_tui.py`, `tests/test_adverge_tui_matrix.py`, `tests/test_part365_composer.py` |
| `GET /api/v3/research/queue` | `gui/backend/research_routes.py:1056` | `tests/test_research_queue_route.py` |
| `GET /api/v3/research/status` | `gui/backend/main.py:93` | `tests/test_adverge_tui.py`, `tests/test_adverge_tui_matrix.py`, `tests/test_adverge_tui_primitives.py` |
| `GET /api/v3/run-contract` | `gui/backend/main.py:882` | `tests/test_adverge_tui.py`, `tests/test_run_contract.py` |
| `GET /api/v3/runs/status` | `gui/backend/runs_routes.py:87` | `tests/test_adverge_tui.py`, `tests/test_hub_runs_card.py`, `tests/test_part333_cost_surface.py` |
| `GET /api/v3/runs/swarm-activity` | `gui/backend/runs_routes.py:101` | `tests/test_swarm_activity.py` |
| `GET /api/v3/runs/swarm-map` | `gui/backend/runs_routes.py:96` | `tests/test_swarm_map_runs.py` |
| `GET /api/v3/runtime/status` | `gui/backend/main.py:855` | `tests/test_adverge_tui.py`, `tests/test_runtime_status_route.py`, `tests/test_runtime_surface_ui.py` |
| `GET /api/v3/security/integrity/status` | `gui/backend/main.py:226` | — |
| `GET /api/v3/security/sbom/status` | `gui/backend/main.py:175` | — |
| `GET /api/v3/settings/config` | `gui/backend/settings_routes.py:39` | `tests/test_adverge_tui.py` |
| `GET /api/v3/settings/workspace` | `gui/backend/settings_routes.py:130` | `tests/test_adverge_tui_matrix.py`, `tests/test_adverge_tui_primitives.py`, `tests/test_workspace_binding.py` |
| `GET /api/v3/specdeck/status` | `gui/backend/specdeck_routes.py:20` | `tests/test_specdeck_service.py` |
| `GET /api/v3/tests/status` | `gui/backend/main.py:331` | — |
| `GET /api/v3/trace/timeline` | `gui/backend/vitals.py:660` | — |
| `GET /api/v3/vitals` | `gui/backend/vitals.py:635` | `tests/test_part358_vitals.py` |
| `POST /api/v3/admission/decide` | `gui/backend/main.py:400` | — |
| `POST /api/v3/agent-plan` | `gui/backend/agent_plan_routes.py:239` | `tests/test_agent_plan.py` |
| `POST /api/v3/agents/activation` | `gui/backend/membership_routes.py:392` | — |
| `POST /api/v3/agents/health/axes` | `gui/backend/membership_routes.py:264` | — |
| `POST /api/v3/agents/init` | `gui/backend/agents_routes.py:46` | — |
| `POST /api/v3/agents/matrix` | `gui/backend/membership_routes.py:81` | — |
| `POST /api/v3/agents/matrix/add` | `gui/backend/membership_routes.py:173` | — |
| `POST /api/v3/agents/matrix/assign` | `gui/backend/membership_routes.py:141` | — |
| `POST /api/v3/agents/matrix/enable` | `gui/backend/membership_routes.py:149` | — |
| `POST /api/v3/agents/matrix/remove` | `gui/backend/membership_routes.py:177` | — |
| `POST /api/v3/agents/matrix/seed` | `gui/backend/membership_routes.py:188` | — |
| `POST /api/v3/agents/matrix/unassign` | `gui/backend/membership_routes.py:145` | — |
| `POST /api/v3/autosim/agent` | `gui/backend/autosim_routes.py:229` | — |
| `POST /api/v3/autosim/discover` | `gui/backend/autosim_routes.py:124` | `tests/test_autosim_routes.py` |
| `POST /api/v3/autosim/handoff` | `gui/backend/autosim_routes.py:191` | `tests/test_autosim_routes.py` |
| `POST /api/v3/autosim/viewer` | `gui/backend/autosim_routes.py:171` | `tests/test_autosim_routes.py` |
| `POST /api/v3/branches` | `gui/backend/main.py:613` | `tests/test_part294_295_sync_cleanup.py` |
| `POST /api/v3/chat/completions` | `gui/backend/connections_routes.py:196` | `tests/test_connections_routes.py` |
| `POST /api/v3/compaction/schedule` | `gui/backend/main.py:414` | `tests/test_part337_navigation.py` |
| `POST /api/v3/data-clean/actions/apply` | `gui/backend/settings_routes.py:284` | — |
| `POST /api/v3/data-clean/actions/preview` | `gui/backend/settings_routes.py:280` | — |
| `POST /api/v3/data-clean/delete` | `gui/backend/settings_routes.py:264` | — |
| `POST /api/v3/data-clean/purge` | `gui/backend/settings_routes.py:272` | — |
| `POST /api/v3/data-clean/restore` | `gui/backend/settings_routes.py:268` | — |
| `POST /api/v3/grader/validate` | `gui/backend/main.py:597` | `tests/test_part294_295_sync_cleanup.py` |
| `POST /api/v3/literature/citations/check` | `gui/backend/literature_routes.py:80` | `tests/test_literature_routes.py` |
| `POST /api/v3/literature/citations/get` | `gui/backend/literature_routes.py:122` | `tests/test_literature_routes.py` |
| `POST /api/v3/literature/datasets/curate` | `gui/backend/literature_routes.py:132` | `tests/test_literature_routes.py` |
| `POST /api/v3/literature/datasets/get` | `gui/backend/literature_routes.py:171` | `tests/test_literature_routes.py` |
| `POST /api/v3/membership/decision` | `gui/backend/membership_routes.py:360` | — |
| `POST /api/v3/membership/hold` | `gui/backend/membership_routes.py:381` | — |
| `POST /api/v3/membership/restore` | `gui/backend/membership_routes.py:323` | — |
| `POST /api/v3/membership/state` | `gui/backend/membership_routes.py:289` | — |
| `POST /api/v3/membership/withdraw` | `gui/backend/membership_routes.py:301` | — |
| `POST /api/v3/membership/withdrawals` | `gui/backend/membership_routes.py:337` | — |
| `POST /api/v3/membership/withdrawals/add` | `gui/backend/membership_routes.py:341` | — |
| `POST /api/v3/membership/withdrawals/clear` | `gui/backend/membership_routes.py:351` | — |
| `POST /api/v3/providers/discover` | `gui/backend/providers_routes.py:304` | `tests/test_adverge_tui_matrix.py`, `tests/test_local_provider_discovery.py`, `tests/test_part382_spec.py` |
| `POST /api/v3/providers/discover/use` | `gui/backend/providers_routes.py:383` | `tests/test_provider_discovery_ui.py` |
| `POST /api/v3/providers/records` | `gui/backend/providers_routes.py:262` | `tests/test_adverge_tui.py`, `tests/test_adverge_tui_matrix.py` |
| `POST /api/v3/providers/records/key` | `gui/backend/providers_routes.py:283` | `tests/test_adverge_tui.py`, `tests/test_adverge_tui_matrix.py` |
| `POST /api/v3/providers/records/models` | `gui/backend/providers_routes.py:678` | `tests/test_adverge_tui_matrix.py` |
| `POST /api/v3/providers/records/promote` | `gui/backend/providers_routes.py:655` | `tests/test_adverge_tui_matrix.py` |
| `POST /api/v3/providers/records/remove` | `gui/backend/providers_routes.py:266` | `tests/test_adverge_tui_matrix.py` |
| `POST /api/v3/providers/records/revert` | `gui/backend/providers_routes.py:270` | `tests/test_adverge_tui_matrix.py` |
| `POST /api/v3/providers/records/selection` | `gui/backend/providers_routes.py:707` | — |
| `POST /api/v3/providers/routes/remove` | `gui/backend/providers_routes.py:610` | `tests/test_adverge_tui_matrix.py` |
| `POST /api/v3/providers/routes/save` | `gui/backend/providers_routes.py:577` | `tests/test_adverge_tui_matrix.py` |
| `POST /api/v3/references/citation-graph` | `gui/backend/references_routes.py:332` | `tests/research/test_s2_client.py`, `tests/test_part380_spec.py` |
| `POST /api/v3/references/distill` | `gui/backend/references_routes.py:211` | — |
| `POST /api/v3/references/doi` | `gui/backend/references_routes.py:265` | `tests/research/test_doi_resolver.py` |
| `POST /api/v3/references/duplicates` | `gui/backend/references_routes.py:400` | `tests/test_part424_shelf_health.py` |
| `POST /api/v3/references/link` | `gui/backend/references_routes.py:119` | — |
| `POST /api/v3/references/links` | `gui/backend/references_routes.py:178` | — |
| `POST /api/v3/references/list` | `gui/backend/references_routes.py:64` | `tests/test_adverge_tui_matrix.py` |
| `POST /api/v3/references/notifications` | `gui/backend/references_routes.py:425` | — |
| `POST /api/v3/references/remove` | `gui/backend/references_routes.py:139` | `tests/test_adverge_tui_matrix.py` |
| `POST /api/v3/references/retry` | `gui/backend/references_routes.py:130` | — |
| `POST /api/v3/references/search/list` | `gui/backend/references_routes.py:239` | — |
| `POST /api/v3/references/search/remove` | `gui/backend/references_routes.py:253` | `tests/research/test_research_closure.py` |
| `POST /api/v3/references/search/run` | `gui/backend/references_routes.py:243` | `tests/research/test_research_closure.py` |
| `POST /api/v3/references/search/save` | `gui/backend/references_routes.py:225` | `tests/research/test_research_closure.py` |
| `POST /api/v3/references/tags` | `gui/backend/references_routes.py:148` | — |
| `POST /api/v3/references/text` | `gui/backend/references_routes.py:158` | — |
| `POST /api/v3/references/trash` | `gui/backend/references_routes.py:450` | `tests/test_part424_shelf_health.py` |
| `POST /api/v3/references/upload` | `gui/backend/references_routes.py:80` | — |
| `POST /api/v3/research/apply` | `gui/backend/ask_routes.py:704` | `tests/test_adverge_tui.py`, `tests/test_adverge_tui_matrix.py`, `tests/test_sequential_apply.py` |
| `POST /api/v3/research/ask` | `gui/backend/ask_routes.py:458` | `tests/test_adverge_tui.py`, `tests/test_adverge_tui_matrix.py`, `tests/test_part365_ask.py` |
| `POST /api/v3/research/assets` | `gui/backend/research_ux_routes.py:1012` | `tests/test_adverge_tui_matrix.py` |
| `POST /api/v3/research/assets/capture` | `gui/backend/research_ux_routes.py:1115` | — |
| `POST /api/v3/research/assets/ingest` | `gui/backend/research_ux_routes.py:1030` | — |
| `POST /api/v3/research/blind-spots/refuse` | `gui/backend/research_routes.py:918` | — |
| `POST /api/v3/research/cards` | `gui/backend/research_ux_routes.py:274` | `tests/test_adverge_tui_matrix.py` |
| `POST /api/v3/research/claim` | `gui/backend/research_ux_routes.py:298` | — |
| `POST /api/v3/research/depth` | `gui/backend/research_routes.py:950` | `tests/test_part353_depth.py` |
| `POST /api/v3/research/evidence` | `gui/backend/research_ux_routes.py:240` | — |
| `POST /api/v3/research/export` | `gui/backend/research_ux_routes.py:748` | `tests/test_adverge_tui_matrix.py`, `tests/test_adverge_tui_primitives.py` |
| `POST /api/v3/research/final-output` | `gui/backend/research_ux_routes.py:488` | `tests/test_adverge_tui_matrix.py` |
| `POST /api/v3/research/final-output-review` | `gui/backend/research_ux_routes.py:658` | `tests/test_adverge_tui_matrix.py` |
| `POST /api/v3/research/final-output-review-decision` | `gui/backend/research_ux_routes.py:707` | `tests/test_adverge_tui_matrix.py` |
| `POST /api/v3/research/final-output-save` | `gui/backend/research_ux_routes.py:893` | `tests/test_adverge_tui_matrix.py` |
| `POST /api/v3/research/final-output-tex` | `gui/backend/research_ux_routes.py:1168` | `tests/test_adverge_tui_matrix.py` |
| `POST /api/v3/research/logs` | `gui/backend/research_ux_routes.py:728` | `tests/test_adverge_tui_matrix.py` |
| `POST /api/v3/research/magero/rotate` | `gui/backend/research_routes.py:932` | — |
| `POST /api/v3/research/plan` | `gui/backend/research_ux_routes.py:65` | `tests/test_adverge_tui.py`, `tests/test_adverge_tui_matrix.py` |
| `POST /api/v3/research/report` | `gui/backend/research_ux_routes.py:251` | `tests/test_adverge_tui_matrix.py` |
| `POST /api/v3/research/reports` | `gui/backend/research_routes.py:986` | `tests/test_adverge_tui_matrix.py`, `tests/test_research_reports.py` |
| `POST /api/v3/research/run-mode` | `gui/backend/research_ux_routes.py:117` | `tests/test_adverge_tui_matrix.py` |
| `POST /api/v3/research/status` | `gui/backend/research_routes.py:718` | `tests/test_adverge_tui.py`, `tests/test_adverge_tui_matrix.py`, `tests/test_adverge_tui_primitives.py` |
| `POST /api/v3/research/steer` | `gui/backend/research_ux_routes.py:96` | `tests/test_adverge_tui.py`, `tests/test_adverge_tui_matrix.py` |
| `POST /api/v3/research/stop` | `gui/backend/ask_routes.py:660` | `tests/test_adverge_tui.py`, `tests/test_adverge_tui_matrix.py`, `tests/test_adverge_tui_primitives.py` |
| `POST /api/v3/research/tree` | `gui/backend/research_ux_routes.py:227` | `tests/test_adverge_tui_matrix.py` |
| `POST /api/v3/settings/workspace/open` | `gui/backend/settings_routes.py:135` | `tests/test_adverge_tui_matrix.py`, `tests/test_workspace_binding.py` |
| `POST /api/v3/settings/workspace/use-user` | `gui/backend/settings_routes.py:154` | `tests/test_adverge_tui_matrix.py`, `tests/test_adverge_tui_primitives.py`, `tests/test_workspace_binding.py` |
| `POST /api/v3/workflows/members` | `gui/backend/membership_routes.py:236` | — |

## UI destinations (5)

| Name | Source | Evidence |
| --- | --- | --- |
| `Library — /library` | `gui/frontend/nav.js:19` | `tests/test_adverge_tui_matrix.py`, `tests/test_part337_navigation.py`, `tests/test_part373_final_reader.py` |
| `Observatory — /observatory` | `gui/frontend/nav.js:21` | `tests/test_part337_navigation.py`, `tests/test_part341_console_density.py`, `tests/test_part347_inspector.py` |
| `Research — /research` | `gui/frontend/nav.js:15` | `tests/research/test_literature_gaps.py`, `tests/research/test_research_closure.py`, `tests/spec/test_registry_cursor.py` |
| `Runs — /runs` | `gui/frontend/nav.js:17` | `tests/test_adverge_tui.py`, `tests/test_data_clean.py`, `tests/test_hub_runs_card.py` |
| `Settings — /settings` | `gui/frontend/nav.js:23` | `tests/test_adverge_tui_matrix.py`, `tests/test_agent_plan.py`, `tests/test_packaging_key_notice.py` |

## AC modes (8)

| Name | Source | Evidence |
| --- | --- | --- |
| `swarm_convergence` | `adverge/modes/registry.py:1` | `tests/assurance/test_generator_contract.py`, `tests/research/test_persona_instructions.py`, `tests/test_action_monitor.py` |
| `swarm_phased` | `adverge/modes/registry.py:1` | `tests/test_adverge_tui.py`, `tests/test_adverge_tui_primitives.py`, `tests/test_ams_phased_mode.py` |
| `swarm_relay` | `adverge/modes/registry.py:1` | `tests/test_adverge_tui.py`, `tests/test_doctor_floor.py`, `tests/test_matrix_floor.py` |
| `swarm_sequential` | `adverge/modes/registry.py:1` | `tests/test_adverge_tui.py`, `tests/test_adverge_tui_matrix.py`, `tests/test_agent_plan.py` |
| `swarm_sidekick` | `adverge/modes/registry.py:1` | `tests/test_agent_plan.py`, `tests/test_config_loader.py`, `tests/test_mode_aliases.py` |
| `swarm_solo` | `adverge/modes/registry.py:1` | `tests/assurance/test_pipeline_gate.py`, `tests/test_adverge_tui.py`, `tests/test_adverge_tui_matrix.py` |
| `swarm_tasktree` | `adverge/modes/registry.py:1` | `tests/test_adverge_tui.py`, `tests/test_part403_spec.py`, `tests/test_part404_spec.py` |
| `swarm_verifier` | `adverge/modes/registry.py:1` | `tests/test_mode_aliases.py`, `tests/test_mode_handoff.py`, `tests/test_part398_spec.py` |

## Orchestration capabilities (3)

| Name | Source | Evidence |
| --- | --- | --- |
| `Batch — batch` | `adverge/orchestration/capabilities.py` | — |
| `RSI — rsi` | `adverge/orchestration/capabilities.py` | — |
| `System — system` | `adverge/orchestration/capabilities.py` | — |

## Narrative guide sections (23)

| Name | Source | Evidence |
| --- | --- | --- |
| `1 · Start a research run` | `docs/user-guide/index.html:86` | `tests/assurance/test_recheck.py`, `tests/security/test_security_closure.py`, `tests/spec/test_spec_integrity.py` |
| `10 · If something looks wrong` | `docs/user-guide/index.html:138` | — |
| `2 · Curated sources` | `docs/user-guide/index.html:92` | `tests/assurance/test_assurance_util.py`, `tests/assurance/test_toolchain_manifest.py`, `tests/research/test_doi_resolver.py` |
| `3 · Runs, agents and the matrix` | `docs/user-guide/index.html:97` | `tests/assurance/test_recheck.py`, `tests/research/test_research_closure.py`, `tests/test_adverge_tui.py` |
| `4 · Library — read what survived` | `docs/user-guide/index.html:102` | `tests/assurance/test_dependency_audit.py`, `tests/research/test_s2_client.py`, `tests/test_adverge_tui.py` |
| `5 · Observatory — is it healthy?` | `docs/user-guide/index.html:108` | `tests/test_adverge_tui_matrix.py`, `tests/test_deb_self_contained.py`, `tests/test_part337_navigation.py` |
| `6 · Settings — providers, keys and tabs` | `docs/user-guide/index.html:113` | `tests/test_adverge_tui.py`, `tests/test_adverge_tui_matrix.py`, `tests/test_adverge_tui_primitives.py` |
| `7 · Agent plan and last run` | `docs/user-guide/index.html:120` | `tests/test_agent_plan.py`, `tests/test_tasktree_roles_routing_ui.py`, `tests/test_ui_minimal_default.py` |
| `8 · The API reader (why raw JSON no longer replaces the page)` | `docs/user-guide/index.html:128` | `tests/test_part398_console_closure.py` |
| `9 · The native window` | `docs/user-guide/index.html:133` | `tests/spec/test_absent_register.py`, `tests/test_final_output_save.py`, `tests/test_part336_packaging.py` |
| `AI use, provenance and limitations` | `docs/user-guide/index.html:153` | `tests/test_ai_disclosure.py` |
| `Adversarial code review — package workflow gate` | `docs/user-guide/index.html:151` | — |
| `Experimental evidence (SpecDeck, default-enabled)` | `docs/user-guide/index.html:148` | — |
| `Hardware envelope (reference)` | `docs/user-guide/index.html:144` | — |
| `How the run reads your question` | `docs/user-guide/index.html:143` | — |
| `Literature provenance — citation audit and dataset curation` | `docs/user-guide/index.html:107` | `tests/research/test_literature_gaps.py`, `tests/research/test_s2_client.py`, `tests/test_design_kit.py` |
| `Program discovery (AutoSim)` | `docs/user-guide/index.html:146` | — |
| `Reading the final output` | `docs/user-guide/index.html:142` | `tests/test_adverge_tui_matrix.py`, `tests/test_advisory_review.py`, `tests/test_final_output_inline_content.py` |
| `Runtime status and provider keys` | `docs/user-guide/index.html:150` | — |
| `Task plan and local tools` | `docs/user-guide/index.html:142` | — |
| `Theme, typography and the progress dock` | `docs/user-guide/index.html:157` | `tests/test_progress_dock.py` |
| `What the run understood before it searched` | `docs/user-guide/index.html:142` | `tests/research/test_doi_resolver.py`, `tests/research/test_research_closure.py`, `tests/research/test_s2_client.py` |
| `Where your data lives — shipped defaults vs private data` | `docs/user-guide/index.html:158` | — |

## How to regenerate

```bash
python3 scripts/user_guide_contract.py
python3 scripts/user_guide_contract.py --check
```
