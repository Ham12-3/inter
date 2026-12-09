# Interview practice coach

Paste a job description to practise three role-specific skills. The coach asks one question at a time and can ask one follow-up per skill. After three to six answers, it gives you a strength with a verified quote, one improvement, and a question to practise next.

## Local setup

Run these commands in PowerShell from the project directory. Use Python 3.13.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

The coach uses Claude through the Anthropic API. Provide credentials one of two ways:

- **Browser sign-in (no key to manage):** install the [`ant` CLI](https://platform.claude.com/docs/en/api/sdks/cli) and run `ant auth login`. The app picks up that sign-in automatically. Leave `ANTHROPIC_API_KEY` empty.
- **API key:** create one in the [Claude Console](https://platform.claude.com/settings/keys) and enter it after `ANTHROPIC_API_KEY=` in `.env`.

`ANTHROPIC_MODEL` is optional and defaults to `claude-opus-5-5`. Environment variables take precedence over the local file. Git ignores `.env`. For Claude Opus 5.5, Claude Opus 5, Claude Sonnet 5.5 and Claude Fable 5.1/5.2, the app turns on Anthropic's server-side refusal fallback, so a request one model declines is retried on another model in the same call.

## Start the app

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py --server.port 8501
```

Open [the local app](http://127.0.0.1:8501). The job description and submitted answers are sent to Anthropic. Keep the tab open during practice. Each interview uses a unique LangGraph thread and an in-memory checkpointer scoped to your Streamlit session. Reloading the page, restarting the server, or selecting **Start new interview** starts a fresh session.

If a model call fails, the screen keeps your question and submitted answer. Fix the reported issue and click **Retry**. The graph resumes from the failed step. You can edit the local `.env` and retry without restarting the server.

## Verify

Run the offline graph and Streamlit UI tests with

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests
```

The tests never call the Anthropic API. They cover the request sent to Claude, error messages for each API failure, refusals and truncated responses, immediate advancement, follow-up routing, the Python limit of one follow-up, both interview lengths, duplicate and blank submissions, quote validation, retries, and fresh sessions.

Run an optional live interview using your configured Anthropic credentials with

```powershell
.\.venv\Scripts\python.exe smoke_test.py
```

This uses scripted candidate answers and the same graph and Claude client as the app. It incurs normal API charges. A successful run prints the generated questions, model name, answer count, and verified quote.
