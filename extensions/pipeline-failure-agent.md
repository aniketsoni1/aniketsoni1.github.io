---
layout: extension
title: "Pipeline Failure Agent"
permalink: /extensions/pipeline-failure-agent/
eyebrow: "VS Code extension"
ext_name: "Pipeline Failure Agent"
tagline: "Find the first real error in a failed pipeline log without leaving VS Code. It uses rules, runs on your computer and labels how sure it is."
description: "Pipeline Failure Agent for VS Code: reads failed pipeline logs and dbt artifacts on your computer, finds the first real error and labels the evidence."
marketplace_id: "AniketSoni.pipeline-failure-agent-vscode"
marketplace_url: "https://marketplace.visualstudio.com/items?itemName=AniketSoni.pipeline-failure-agent-vscode"
repo_url: "https://github.com/aniketsoni1/pipeline-failure-agent"
version: "0.1.1"
first_published: "July 2026"
---

Open a failed run's log file, or a dbt project's run artifacts, and the extension looks for the **first meaningful error** instead of the hundred errors that follow it. It classifies the error and writes a ranked report in which every finding says **how well it is supported**.

> **Rules first, and private.** The analysis runs on your computer. Secrets and personal data are masked before anything is inspected. There is **no telemetry**, and version 0.1 makes **no network requests**.

The extension and the `pipeline-agent` command-line tool use the same core, so both give the same answer.

## What works today

| Source | Status in version 0.1 |
| --- | --- |
| Local log files (Python, SQL, dbt) | Works with your own files |
| dbt artifacts (`run_results.json`, `manifest.json`) | Works with your own files |
| GitHub Actions, Databricks, Snowflake, MongoDB, Jira | **Sample data only.** These connectors run on recorded examples and show how findings from several systems fit together. They do not connect to a real account yet |
| AI explanations | Prepared in the settings, but no provider is included yet |

## Features

- **First real error** - separates the first meaningful error from the errors it causes later.
- **Root-cause report** - ranked explanations with a visible score from 0 to 1.
- **Labeled evidence** - each finding is marked `confirmed`, `strong_correlation`, `inference`, `assumption` or `missing_information`.
- **Comparison with a good run** - shown in the recorded examples. For your own logs it needs the command-line tool and a small metadata file.
- **Works on a log file** - run it on the open `.log` file, or right-click a `.log` file in the Explorer.
- **Markdown report** - save the full report as a `.md` file.
- **Masked secrets** - passwords, tokens and personal data are masked before the analysis starts.
- **Sample failures** - the side panel contains four recorded failures, so you can try the report without a real incident.

## Getting started

### 1. Install

Search **"Pipeline Failure Agent"** in the VS Code Extensions panel, or use the command at the top of this page.

### 2. Open the panel

Click the **Pipeline Failure Agent** icon in the Activity Bar. **Connections** lists the sources from the table above. **Recent Failures** contains four recorded examples in this version.

### 3. Investigate a failure

| You have… | Do this |
| --- | --- |
| A local log file | Open the `.log` file and run **Pipeline Agent: Investigate Active Log File** - or right-click the file in the Explorer. |
| No incident at hand | Click one of the recorded examples in **Recent Failures**. |

All actions are also in the Command Palette (`Cmd`/`Ctrl`+`Shift`+`P` → type "Pipeline Agent").

### 4. Read the report

The report panel opens with the ranked root-cause hypotheses, each with its confidence score and labeled evidence. Where a baseline is available, the failed-vs-healthy diff is shown inline.

### 5. Export it

**Pipeline Agent: Export Incident Report** writes the full report to a Markdown file. **Pipeline Agent: Create Jira Issue from Report** shows how the approval step works. It runs on sample data and does not create a real issue yet.

## Commands

| Command | Description |
| --- | --- |
| `Pipeline Agent: Investigate Active Log File` | Analyze the log in the active editor |
| `Pipeline Agent: Investigate Run…` | Open one of the recorded platform examples by id |
| `Pipeline Agent: Export Incident Report` | Save the last report as Markdown |
| `Pipeline Agent: Create Jira Issue from Report` | Show the approval step (sample data, no real issue) |
| `Pipeline Agent: Refresh` | Reload the side panel |

## Settings

| Setting | Default | Description |
| --- | --- | --- |
| `pfa.redaction` | `strict` | Secret/PII redaction level applied before analysis (`strict` \| `standard` \| `none`) |
| `pfa.correlate` | `true` | Look for related changes and earlier incidents (sample data for the platforms) |
| `pfa.ai.enabled` | `false` | Reserved for an optional explanation step. No provider is included yet |
| `pfa.ai.provider` | `""` | Reserved for the provider name |

## Privacy

The analysis runs in your VS Code environment. Secrets and personal data are masked before any content is inspected. Version 0.1 makes no network requests and sends **no telemetry**. A later version that connects to a platform will ask you first.

See the full [privacy policy]({{ '/extensions/privacy/' | relative_url }}) for details.

## Requirements

- VS Code **1.85** or later.
- A log file of a failed run, or dbt run artifacts.

## Links

- [Source, docs and issues on GitHub](https://github.com/aniketsoni1/pipeline-failure-agent)
- [Changelog](https://github.com/aniketsoni1/pipeline-failure-agent/blob/main/CHANGELOG.md)
- [Report an issue](https://github.com/aniketsoni1/pipeline-failure-agent/issues)
- License: [Apache-2.0](https://github.com/aniketsoni1/pipeline-failure-agent/blob/main/LICENSE)
