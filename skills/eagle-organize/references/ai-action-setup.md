# Setting up the official Eagle AI Action plugin with our rules

AI Action is Eagle's own plugin (`Plugins/ai-action`, v1.0.3). It runs AI Rename / AI Description /
AI Tags / AI Folders as one workflow, with custom instructions, and can run on import.

Its model configuration lives in the official **ai-sdk** plugin (`Plugins/ai-sdk`), stored encrypted in
`config.bin`. There is no HTTP config API for it (the ai-sdk HTTP server on 41597 only serves static
files), so this is set through the Eagle UI.

## 1. Model: use the local gateway, not a cloud provider

The ai-sdk supports OpenAI, Anthropic, Gemini, DeepSeek, Ollama and **Custom (baseURL + apiKey)**.
Because your upstream provider changes from time to time, configure a **Custom** provider pointed at
EasyCLIProxyAPI. AI Action then only knows one endpoint, and which account the gateway proxies to
stops mattering.

| Field | Value |
|---|---|
| Provider | Custom (OpenAI-compatible) |
| Base URL | `http://127.0.0.1:8317/v1` |
| API key | the `apiKey` in `~/.omp/agent/models.yml` under `easy-cliproxyapi` |
| Model (fast, cheap) | `max/claude-haiku-5-5` |
| Model (best quality) | `dad/claude-opus-5.5` |

Ollama (`http://127.0.0.1:11434`) is the other provider-stable option if a local model is set up.

## 2. Custom instructions

### AI Rename

> Name each image with lowercase ASCII kebab-case: 3 to 8 words, words separated by hyphens, no
> spaces, no underscores, no parentheses, no numbers as a suffix. Order: the main subject first, then
> the features that tell it apart from similar images (pose, expression, framing, medium, notable
> composition). Include text that is clearly readable in the image. Leave out generic words such as
> image, picture, design, nice. Do not include the file type or the dominant colour, those live in tags.
> Do not guess brands, artists or models. If the image is unreadable or has no clear subject, leave the
> name unchanged.

### AI Tags

> Apply tags from these existing groups and nothing else. Never invent a new tag.
>
> Type (pick exactly one): poster, editorial, illustration, infographic, architecture-map, photograph,
> ui-screen.
> Color (pick exactly one): blue, green, black, brown, red, orange, yellow, pink, purple, neutral.
> Subject (both may apply): has-people, big-headline.
> Style (all that apply): minimal, retro, hand-drawn, pastel.
>
> Type means what the picture is mainly about: poster = lettering or headline is the subject;
> editorial = a magazine or book page where the layout is the subject; illustration = drawn or painted
> artwork; infographic = charts, timelines, diagrams; architecture-map = plans, elevations, maps;
> photograph = a camera image; ui-screen = a website or app screen.
> Subject is for visible people or characters and for a large word as a main element.
> Style is for a restrained layout with lots of empty space, a vintage look, visible hand-drawn line or
> brush work, and soft low-saturation colour.

### AI Description

> Describe what the image shows in one sentence, then note the medium, the layout, the light and the
> main colours. Describe only what is visible; no interpretation, no guesses about the brand or the
> designer. Write in English.

## 3. What stays with the local pipeline

AI Action cannot do these, so the `eagle-organize` skill keeps them:

- Smart folders derived from `taxonomy.yaml` (Eagle smart folders are rule-based, not AI-driven).
- The `needs-review` queue. AI Action returns no probabilities, so there is no confidence band.
- The pixel-measured dominant colour, which is more consistent than asking a model for a colour.

Run both: AI Action on import for names and tags, the local pass for smart folders and the review
queue.
