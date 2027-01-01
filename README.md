# PlanProof

**[Open the live PlanProof prototype](https://saisarvesh1234.github.io/PlanProof/)** · No sign-in required

Try the headset brief, enter ₹7 lakh and ask why Hugo was left out. Replace the most expensive creator, apply the preview, then cut the budget to ₹6 lakh. Review the changes and approve or download the plan.

The browser demo offers three campaigns. Every budget uses the same browser optimizer, creator constraints and 1,500 confirmation trials. The selected campaign downloads anonymous simulated views (up to 7.6 MB). Edits stay in the tab. Run the Windows app below for local Qwen, fresh simulations and the full optimizer. Regenerate the [browser data](docs/forecasts.json) with `python export_web.py` after preparing the public model.

## Full dashboard

Turn a campaign brief into a creator shortlist, a budget per creator and a range of expected views. Ask why someone was picked, change the plan, then approve and export it as CSV or PDF. Approval saves a local record. It never contacts creators or spends money.

## Run on Windows

Install **64-bit Python 3.11–3.13**. Open PowerShell in the project folder and run

~~~powershell
.\run_demo.bat
~~~

Keep the terminal open and visit [PlanProof on port 8502](http://127.0.0.1:8502) once the server starts. First launch installs dependencies, downloads about **875 MiB** of public data and Qwen 0.5B weights, and trains the models locally. Later launches reuse these files. No API key is required.

- Look for **Public pilot** and select **Latest** to see **Influencer Intel v3**. If Qwen is unavailable, planning still works in **Limited mode**.
- For a smaller synthetic demo, run `.\run_demo.bat --demo` and open [port 8501](http://127.0.0.1:8501).
- Press **Ctrl+C** to stop the local server.

## Try a campaign

Enter this brief and select **Plan from my sentence**

> Promote a gaming headset with ₹7 lakh. Target 1 million views. Include esports and avoid violent or adult content.

Check **Allocation** and **Stress & repair**. Then ask

> I don’t like the most expensive creator. Replace them without increasing my budget.

Review the preview before applying it. **Decision evidence** shows how the agents resolved disagreements.

## How the plan works

| Component | Role |
| --- | --- |
| [Brief parser](planproof/briefing.py) and local Qwen | Interpret requests and follow-ups. Python validates amounts and constraints. |
| [Influencer Intel](planproof/intel.py) | Forecast views and an 80% range using trained trees and up to 60 prior posts. |
| [Trend Scout and Campaign Auditor](planproof/agents.py) | Estimate topic growth and flag unusual activity or poor brand fit. |
| [Optimizer](planproof/optimizer.py) and [simulator](planproof/simulation.py) | Allocate posts within budget, stress-test the plan and compare repairs. |

## Development results

Lower mean absolute error on log views is better. Compare models within each row.

| Sample | Influencer Intel | Last 10 median | Last 10 mean | Qwen 0.5B |
| --- | ---: | ---: | ---: | ---: |
| [19,757 later posts](evidence/result.json) | 0.9961 | 1.0446 | 1.3524 | — |
| [100 matched posts](evidence/qwen.json) | 1.0063 | 1.0498 | 1.4577 | 1.4322 |

On later posts the model reduced log error by **4.6% against the median** and **26.3% against the mean**, using unrounded scores.

The 80% range covered **78.98%** of later posts. In a [separate five-date replay](evidence/development.json) using the earlier forecaster, the planner’s picks received 228.8 million views versus 217.3 million for follower ranking and 234.3 million for the optimizer without agents. The dates overlap.

**Data and limits.** We filtered [YouNiverse v1.1](https://zenodo.org/records/4650046) by Manoel Horta Ribeiro and Robert West ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)), replaced creator identifiers and derived topics from titles. The sample is historical and partial. Views and subscriber counts came from later snapshots. Prices and campaigns are simulated.

## Reproduce the results

Use a **separate fresh checkout** for the development replay. It stops if data or experiment folders already contain files.

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe reproduce_public.py
~~~

See `runs/competition/scores-v2.json` and `runs/experiments/forecast-v3/result.json`. For the optional 100-post comparison, keep the public dashboard running with Qwen connected and run `.\.venv\Scripts\python.exe -m planproof.forecast_trial --qwen` in a second terminal in that checkout.

For tests, install `requirements-dev.txt` and run `.\.venv\Scripts\python.exe -m pytest -q`.

**AI disclosure.** OpenAI Codex assisted with development, debugging, testing and documentation. Qwen 0.5B runs locally in the app.
