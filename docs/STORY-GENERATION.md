# Local story generation

Story generation is an explicit, opt-in command. It uses the configured local
Ollama endpoint and prints the generated text to the terminal; it does not write
story files.

```bash
python3 scripts/generate-story.py "Write a short mystery about a lost library card."
python3 scripts/generate-story.py --max-words 250 "Write a hopeful science-fiction story about a rooftop garden."
python3 scripts/generate-story.py --eval
```

The model is selected with `--model` or `AGENT_MODEL`; the endpoint is selected
with `--url` or `OLLAMA_URL`. Output is capped at 500 words by default and can be
set from 1 to 2,000 words. The request also sets Ollama's generation-token cap,
then applies a final word-boundary truncation locally. The fixed prompts in
`eval/generative/story-prompts.json` provide a repeatable, qualitative regression
set; `--eval` reports each story and checks that output is non-empty and within the
requested word limit. Model output still requires human review for story quality.
