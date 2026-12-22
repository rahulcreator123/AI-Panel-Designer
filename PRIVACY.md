# PanelForge AI Privacy Policy

**Effective date:** December 22, 2026
**Developer:** Rahul S, independent developer

This policy describes the PanelForge AI Forge app for Jira. It does not describe Atlassian's handling of Jira data or other software in this repository.

## Information the app accesses

When PanelForge AI is opened from a Jira issue, its Forge resolver makes a read-only Jira request on behalf of the current user. It requests the issue key, summary, description, issue type, status, assignee display name, labels (up to 20), and project name. Jira access is subject to the user's Jira permissions and the app's `read:jira-work` scope.

The app uses the issue key and project name to initialize the design's project name, and displays the issue key and summary as context. The resolver also returns the other requested fields to the app, but the design workflow does not use them as engineering inputs. The full-page workspace has no issue context and does not make this issue request.

Users may enter requirements and design information. The app processes these inputs in the browser to produce preliminary calculations, diagrams, schedules, and reports. Inputs and generated designs may contain information the user chooses to enter, including personal or confidential information.

## Personal information and storage

Jira issue summaries, descriptions, assignee names, labels, and project details may contain personal information. PanelForge AI accesses issue fields transiently to provide Jira context, but does **not** persist personal information to a developer-operated database, Forge storage, or another server-side application store.

The app uses the browser's `sessionStorage` only for a non-personal review-status value (for example, “Draft”). It does not save issue contents, prompts, or design specifications to browser storage. Design data is held in the active browser page while the app is in use. Files the user exports are downloaded to a location chosen by the user and are then under the user's control.

PanelForge AI has no application-level analytics or logging integration. Atlassian Forge may process request, diagnostic, or operational information as part of hosting and operating the Forge platform, under Atlassian's terms and privacy practices.

## Sharing and external services

The app uses Jira APIs through Atlassian Forge and does not send prompts, issue data, or designs to an external AI provider or other third-party API. It performs deterministic parsing and calculations; it does not use AI inference. The app does not sell personal information.

Atlassian hosts the app's static resources and Forge resolver. Atlassian's handling of data in its services is governed by Atlassian's own terms and privacy policy.

## Retention and requests

Because the developer does not maintain a persistent store of issue data or design inputs, there is no developer-side design record to retrieve or delete. Browser session storage is controlled by the user's browser and session. Exported files are controlled by the user. Jira issue data remains in Jira and is managed through the Jira site and Atlassian.

For questions about PanelForge AI, use the project's [GitHub Issues page](https://github.com/rahulcreator123/AI-Panel-Designer/issues). Do not include credentials, personal information, or confidential Jira content in a public issue. For access, correction, or deletion requests concerning information held in Jira, contact the Jira site administrator or Atlassian.

## Security

Jira requests use Forge's user-authorized API. The app does not receive or store Jira passwords or API tokens. No online service can guarantee absolute security; users should avoid entering information they are not authorized to process or export.

## Changes

This policy may be updated if the app's data practices change. The effective date above will be updated when a revised policy is published.
