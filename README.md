# AI Dental Radiograph Compare

A free, independent comparison of AI software that reads dental radiographs, written for UK dental practices. It covers MHRA registration and class, UK availability and price, practice software links, the evidence behind each tool and its data terms. A short finder suggests which tools fit your practice.

Compiled by Dr Vivian Nzegbulem (Dental Amplify). Built with Claude.

**Not clinical advice.** Registration on the MHRA register is not an MHRA approval or endorsement, and Class I devices are self-declared by the manufacturer. Always check with the vendor before you sign up.

## How it stays up to date

```
1st of every month
  └─ GitHub Action runs scripts/monthly_check.py
       ├─ reads the MHRA public register (PARD) and compares it with last month
       ├─ asks Claude (with web search) to recheck every tool and look for new ones
       ├─ updates data/tools.json with sourced changes
       └─ opens a pull request with a report (reports/YYYY-MM.md)
You read the report
  └─ Merge  → Netlify republishes the page with the new "last checked" date
  └─ Close  → nothing changes
```

Nothing goes live without a person merging the pull request.

## What's in here

| Path | What it is |
|---|---|
| `index.html` | The comparison page (one file, no build step) |
| `data/tools.json` | All the tool facts. Edit this to change the page |
| `data/mhra-watch.json` | Last month's MHRA register snapshot (created by the first run) |
| `scripts/monthly_check.py` | The monthly checker |
| `.github/workflows/monthly-check.yml` | Runs the checker on the 1st of each month |
| `reports/` | One report per month |

## Make your own copy

You can copy this whole system, including the monthly checker, for your own topic or country.

1. **Copy the repo.** Click **Use this template** or **Fork** at the top of this page.
2. **Put the page online.** In [Netlify](https://app.netlify.com), choose *Add new site → Import an existing project*, pick your copy, leave the build command empty and set the publish directory to `.`. Every merge now republishes the page.
3. **Give the checker a Claude API key.** Create a key at [console.anthropic.com](https://console.anthropic.com). In your repo go to *Settings → Secrets and variables → Actions → New repository secret*, name it `ANTHROPIC_API_KEY` and paste the key.
4. **Let the Action open pull requests.** *Settings → Actions → General → Workflow permissions*: choose *Read and write permissions* and tick *Allow GitHub Actions to create and approve pull requests*.
5. **Try it.** *Actions → Monthly check → Run workflow*. A pull request with the report appears a few minutes later.
6. **Make it yours.** Change the tools in `data/tools.json`, the wording in `index.html`, and the prompt and register search in `scripts/monthly_check.py`.

### What it costs

Netlify and GitHub Actions are free at this size. Each monthly check uses the Claude API, typically a few US dollars per run, depending on how many tools you track and how much searching is needed. You can set a spending limit in the Claude Console.

### Privacy

The checker only reads public web pages and the public MHRA register. Never put patient information or patient radiographs into this repo or into the tool data.

## Feedback

Spotted a change or a missing tool? Email support@dentalamplify.com or open an issue.

Choosing a tool? Check that it's compliant before you roll it out: [dentalcompliance.app](https://dentalcompliance.app).

## Licence

Code: MIT (see `LICENSE`). Tool data and wording: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Reuse them freely, with credit to Dr Vivian Nzegbulem / Dental Amplify.
