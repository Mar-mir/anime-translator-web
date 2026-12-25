# 🎬 Subtitle Translator — Movies & Series

A browser-based subtitle translator for movies and TV series. Upload an SRT or ASS/SSA file, choose any target language (for example Spanish, Japanese, or Persian), and download the translated subtitle in the same format. Translation runs against either an OpenAI-compatible API or Google AI Studio (Gemini).

**Live browser version:** https://mar-mir.github.io/anime-translator-web/

## Features

- SRT and ASS/SSA subtitle translation into any language the user chooses
- ASS/SSA timing, styles, and override tags (`{\pos(...)}`, etc.) are preserved
- Two-column preview with manual editing of each translated line
- Download in the same format as the input, named after the target language
- Multiple API keys and a provider switch (OpenAI-compatible / Google AI Studio)
- Responsive dark UI for desktop and mobile
- Browser-only mode keeps API keys in the visitor's `localStorage`

## Online deployment

The GitHub Pages build in `docs/` is fully client-side: uploads, parsing, subtitle translation, and download all happen in the browser, and the visitor's API key never leaves their machine (it is sent only to the selected provider from their browser).

For a server-side deployment, `render.yaml` is ready for a Render Web Service that runs the Flask app. Note that the Flask version stores API keys in `config.json` on the server; for a public multi-user deployment, key handling and storage need to be redesigned first.

## Run locally (Flask version)

```bash
pip install -r requirements.txt
python app.py
```

Then open http://localhost:5001

## Configuration

Open the **Settings** tab and pick a provider:

| Setting | Default | Notes |
|---|---|---|
| Provider | OpenAI-compatible API | Or Google AI Studio (Gemini) |
| Base URL | `https://api.openai.com/v1` | OpenAI-compatible endpoint |
| Model | `muse-spark-1.3-contributor-free` | For Google, `gemini-2.0-flash` |
| Lines per request | `20` | Subtitle lines per API call |

### Getting a Google AI Studio API key

1. Open https://aistudio.google.com/apikey
2. Sign in with your Google account.
3. Click **Create API key** and choose or create a project.
4. Copy the key and paste it into the API key field.
5. Save the settings and click **Test connection**.

Keep the key private — it is stored in your browser and sent only to Google.

## Project structure

```
anime-translator/
├── app.py              # Flask backend
├── srt_parser.py       # SRT parser
├── ssa_parser.py       # SSA/ASS parser (timing kept intact)
├── translator.py       # Translation engine (OpenAI-compatible + Gemini)
├── templates/
│   └── index.html      # Flask UI
├── docs/
│   └── index.html      # Static GitHub Pages build (no backend)
├── index.html          # Pages entry point (copy of docs/index.html)
├── sample.srt          # Sample subtitle
├── requirements.txt    # Dependencies
└── README.md
```

## Subtitle formats

### SRT

```srt
1
00:00:01,000 --> 00:00:03,500
Hello, how are you?

2
00:00:04,000 --> 00:00:06,500
I'm doing fine, thanks.
```

### SSA/ASS

`.ass` and `.ssa` files are supported. Only the `Text` column of `Dialogue`
lines is translated — `Start`/`End`, styles, layers, and headers
(`[Script Info]`, `[V4+ Styles]`) are preserved, and leading tags such as
`{\pos(400,570)}` are put back in place.

## Notes

- **Batching:** subtitles are translated in batches with surrounding context lines for better quality.
- **Manual editing:** click any translated line to edit it before downloading.
- **Output:** the downloaded file keeps the input format and is named after the target language.
- **SSA timing:** timing is untouched because only the text is replaced.

## Troubleshooting

| Problem | Fix |
|---|---|
| API error | Check the API key and provider |
| File not accepted | Use `.srt`, `.ass`, or `.ssa` |
| Translation is slow | Lower the lines-per-request value |
| Browser connection fails | The provider may block browser (CORS) requests; use the Flask version |

## License

MIT License

## Built with

- [Flask](https://flask.palletsprojects.com/) — web app
- [OpenAI API](https://platform.openai.com/) / [Google AI Studio](https://aistudio.google.com/) — translation
