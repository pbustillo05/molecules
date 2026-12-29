# Ballots

The owner answers decisions and questions on HTML ballots, not in chat. Every ballot uses this one format.

## Making a ballot

1. Create `workflow/ballots/<yyyy-mm-dd>-<slug>/`, copy `template/index.html` into it, and write `ballot.json`:
   ```json
   {"title": "...", "lede": "what this ballot is for; paragraphs separated by blank lines",
    "footer": "Source: `workflow/ballots/<dir>/`",
    "groups": [{"key": "g1", "title": "Group title", "hint": "optional", "chip": "optional filter label"}],
    "panels": [{"summary": "Decided without a vote", "items": ["..."]}],
    "cards": [{"id": "A1", "group": "g1", "title": "...", "now": "context",
               "options": [{"k": "a", "label": "...", "effect": "what this option changes"}],
               "rec": "a", "why": "reason for the recommendation", "stakes": "contested|mixed|low"}]}
   ```
   A card without `options` is a free-text question. Text supports `**bold**`, `` `labels` ``, `$math$` and `- ` lists.
2. Each decision card is self-contained: what the draft does now, what each option changes, what is gained and lost, and a recommendation with its reason. Refer to mathematics by label. Decide logistics yourself; ballot only content, presentation and scope.
3. Publish both files with `publish_files` (Claude artifacts), then declare `{"db":{"rules":[{"path":"","read":"view","write":"owner"}]}}`. Record the URL at the end of this file. To change cards, edit `ballot.json` and republish that file with `slug` and `base_version`.

## Reading answers

- Answers live in the database collection `responses`, one document per card id (`verdict`, `note`, `updatedAt`), plus `responses/_general`.
- The owner answers asynchronously, so always list the whole collection, never filtered by time.
- An unanswered decision card takes the recommendation; an unanswered question means "use the record".
- Transcribe every ruling into `workflow/DECISIONS.md` (create it if needed) the same day. Tools without artifact access read that file.
