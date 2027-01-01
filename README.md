# PlanProof

Choose creators, decide how many posts to buy and see what could go wrong before committing a campaign budget. Prices are fictional. Approval records a decision without contacting creators or transferring money.

[Beginner guide](#beginner-guide) | [Reports](#reports) | [Setup](#first-run-on-windows) | [Data](#public-data-and-limitations) | [How it works](#architecture-and-model-card) | [Hosting](#run-planproof-for-a-team) | [Handoff](#delivery-guide)

## Start the public demo on Windows

Install 64-bit Python 3.11–3.13 (tested with 3.13). Extract the repository ZIP or clone it. Open PowerShell in the folder containing this file and run

~~~powershell
.\run_demo.bat
~~~

Keep the terminal open. The first run needs internet and several minutes for setup. It creates a virtual environment, installs dependencies, downloads the YouNiverse sample from Zenodo, trains the development models and downloads Qwen2.5 0.5B Instruct Q4_K_M from Hugging Face. Allow about **875 MiB for data and weights**, plus Python packages and working space. Files are checked against pinned SHA-256 hashes. Subsequent launches reuse the local data, models and packages.

Once the server is ready, open [PlanProof on port 8502](http://127.0.0.1:8502). Look for **Public pilot**, **Influencer Intel v3** on **Latest**, and **Qwen 0.5B** under **Reasoning**. No API key is required. The launcher runs development checks only. It never starts the official evaluation.

For a smaller synthetic demo use `.\run_demo.bat --demo` and open [port 8501](http://127.0.0.1:8501). This skips the public data and Qwen downloads.

## Reproduce the public forecast

For the **full development replay**, use a separate fresh checkout with Python 3.11 to 3.13. Install the dependencies in requirements.txt, then run the following command with the environment's Python interpreter. It downloads the public YouNiverse sample, runs the development evaluation and rebuilds the v3 comparison. Allow about 406 MiB for the archive input plus working space. The script refuses to overwrite existing data or runs. Skip it for the interactive demo.

```powershell
.\.venv\Scripts\python.exe reproduce_public.py
```

On the public dashboard, try “Promote a gaming headset for 7 lakh. Target 1 million views. Include esports. Avoid violent and adult content.” Then ask “I don't like the most expensive creator. Replace them without increasing my budget.” The preview holds the other bookings fixed. The dashboard starts at 0.45 topic shock. The research and CLI default remains 0.32.

[Development evidence](evidence) contains aggregate results, configuration hashes and the selection rule. The 100-post Qwen comparison is a separate experiment using the local model. Read the instructions below for that optional comparison. Model binaries, individual predictions, creator metadata and campaign histories stay local. Use the data only for this challenge. No official scores appear in the development evidence.

## Beginner guide

### Your first campaign

1. Open PowerShell in the project folder. Run the command below and leave the terminal open.

   ```powershell
   .\run_demo.bat
   ```

2. Open [the campaign studio](http://127.0.0.1:8502). Keep **Qwen 0.5B** selected for local interpretation and conflict review. **Limited mode** also accepts campaign sentences and keeps the forecast and risk simulator available.
3. Pick **Gaming headset**. Keep the ₹10,00,000 budget, 10,00,000 target views and suggested topics. Click **Build spending plan**.
4. In **Allocation**, look for the largest expense and check whether many creators cover the same topic. Under **Decision evidence**, select a creator to compare their usual views with the forecast and review warnings.
5. Open **Stress & repair**. Check the chance of reaching your target and how many views you might lose in a bad week. A missed post still costs its full price.
6. Type `Cut the budget to 6 lakh` and click **Apply or explain**. Compare the versions. At 35% of the new budget, one creator can receive at most ₹2,10,000. A ₹3,00,000 post no longer fits.
7. In **Approve & export**, record the latest version and download the allocation, scenarios and report. Reopen a previous version from **Decision history**. Press **Ctrl+C** in the terminal when finished.

### Ask the campaign assistant

Use the full Streamlit app for this walkthrough. The standalone HTML presentation has 45 preset plans and a smaller command list.

- In **Brand preferences** on the new campaign screen, optionally save your brand name, strategy, excluded phrases and preference for creators below 50,000 followers. These defaults belong to the current history database. In local mode, anyone using that workspace shares them. To reset, clear the name and phrases, select Balanced, uncheck the preference and save.
- Choose **Custom** and try `Launch sunscreen and skincare for students. Spend 10 lakh for 1 million views. Avoid medical claims.` Click **Plan from my sentence**. Confirm the budget if the brief leaves it out.
- For a more detailed campaign, try `Promote a gaming headset without violent or adult content. Include esports. Budget 7 lakh. Target 1 million views. Topic shock 0.5. No other promotions in the same video.` Check the saved settings under **My recommendation**. You can also specify `miss probability 7%` and `repeat dependence 0.5`. These inputs override the corresponding stress sliders for sentence planning.
- Try a budget in words. `I have seven lakhs to promote a gaming headset. Aim for ten million views. Avoid creators who promote betting. Prefer small esports creators. Make our product the only promotion in the video.` Check **What I understood** and the budget preview. This gives INR 7,00,000 and 1,00,00,000 target views. The smaller-creator preference favors accounts below 50,000 followers.
- Enter one amount for each field. If a custom sentence has no budget, enter or confirm a spending limit. If it has no view target, check the target shown from settings. **Plan from my sentence** uses the stated amounts. **Build spending plan** uses your form edits and asks for confirmation if amounts differ. Add `allow one popular creator if necessary` to limit the plan to at most one creator with 50,000 or more followers. The planner can choose zero or one. Multiple posts from that creator count once. The same limit applies to repairs and the follower comparison. Requests for an exact count, such as `require exactly one popular creator`, still need manual review. Continuing past that warning leaves the requested count unenforced.
- Topic shock controls the strength of shared variation across creators. A value of 0.5 does not mean a fixed 50% loss. Exclusions filter recent captions by phrase. Confirm video content and exclusive sponsorship directly with each creator before booking.
- Read **My recommendation**. The target chance counts simulated outcomes. P10 is the view count beneath which roughly one in ten outcomes falls.
- Ask `Who is our most important creator?`, then `What if they fail?` and `Replace them with someone safer`. The assistant remembers the last creator discussed and up to 12 exchanges in this browser session. Previewing a change leaves the saved plan alone. **Use this preview** saves a new version.
- Try `Reduce my budget by 20% and make it safer`. Direct instructions save a revision. Ask `What if I cut the budget to 6 lakh?` for a preview. To change eligibility, try `Add makeup` or `Avoid gambling` separately. PlanProof checks the pool again before offering a preview.
- **Budget check** tries 60% and then 80% of the budget when the current plan reaches the target in at least 95% of trials. It stops at the first cheaper plan meeting that threshold. This limited search can miss other savings. With a lower chance, it checks other strategies instead. **Delivery risk** shows a paid miss and a possible replacement before booking.
- Open **How the agents resolved disagreements** to see the evidence. Where a penalty or cap was applied, check whether removing it changes any purchase. **Executive summary** collects the findings. With Qwen connected, you can ask it to prioritize a finding. Python supplies all figures.
- Select **Approve & export** when satisfied. Only the latest version can be approved. Approval does not contact creators or transfer funds.

### Read your results

In the local historical report, synthetic campaign **C001** spent ₹2,50,000 on 15 posts across six creators. Its planning date differs from the live demo.

| Measure | C001 | Meaning |
| --- | ---: | --- |
| Simulated mean | 660,100 | Average views across possible outcomes |
| P10 | 325,509 | Roughly one in ten simulated outcomes came in below this value |
| Chance of target | 97.1% | Share of trials reaching the 250,000-view target |
| Replay | 783,758 | Views from the fictional creators' subsequent posts over 28 days |

A repair changes the creator mix. It must improve the average of the worst tenth of outcomes by 3% and keep 95% of mean views in two simulation rounds. Editing the budget creates a new version even when a repair was declined.

### Common questions

- **Only Limited mode appears.** Click **Refresh local models**. If the model file is missing, see [local model setup](#optional-runtime-language-model).
- **Too few eligible creators.** Broaden the topics or raise the budget. The planner needs four eligible creators.
- **Which AI does what?** The forecast uses trained decision trees. The optimizer chooses affordable posts. Qwen interprets requests and weighs conflicting evidence. Its suggestions still pass through the planner's spending limits.

## Plan, challenge and replay a campaign

Run `.\run_demo.bat` in PowerShell for the public pilot. Use `.\run_demo.bat --demo` for synthetic data. Public creator names and avatars are fictional aliases.

1. Try **Launch SPF 50 and skincare for students with 4 lakh. Avoid medical claims.** Choose **Plan from my sentence**. The rule parser works offline. When no topic matches, Qwen 0.5B can suggest topics for you to review. Choose **Use these suggested topics** or select topics manually in settings. The model also reviews up to three conflicts per plan. Remaining disagreements receive a rule-based discount. Verify the saved amount, topics and exclusions. Audience and sales intent describe the request. The available data supports view forecasts only.
2. If the pool is too small, check the counts before and after the creator limits. Related topics require a separate click. To specify exact fields instead, expand **Adjust budget, topics and stress settings** and choose **Build spending plan**. Prices, budget and the 35% cap can still make a plan infeasible.
3. Compare **Growth**, **Balanced** and **Conservative** in **Strategies**. Read mean views, P10, target probability and views per rupee together. Identical results mean the strategies chose the same allocation. Preview a replacement to see the cost and forecast differences before saving.
4. Try `Reduce budget by 20%`, `Make it safer`, `Use more small creators`, `Compare plans` or `Undo`. With an actual ID from **Decision evidence**, try `Why C183?`, `Include C183`, `Remove C183`, or `What if C183 fails?`. Include and remove impose hard requirements. A preference boosts the scores of creators below 50,000 followers. Undo copies the prior version and retains history.
5. In **Decision evidence**, compare the forecast with prior results and inspect the publishing trend, risk indicators and resulting action. **Spike review** prioritizes unusual two-week rises. Inspect the chart before acting on a flag.
6. In **Stress & repair**, choose unavailable creators, a topic loss, dependence or a budget reduction. **Simulate and recover** compares the saved plan, disruption and a possible new booking. Missed posts cost the full rate. Recovery assumes you can still change the booking. Saving the recovery keeps the mix and resets the temporary topic loss.
7. Start a new campaign and choose an earlier **Planning window**. Build a plan, then use **Replay** to reveal subsequent posts. Each plan gets up to the number of posts booked per creator. Missing posts receive zero. The follower strategy uses the same rates, budget, structural limits and excluded IDs. Both plans must include required IDs.

### Influencer Intel v3 for the latest public window

New plans on **Public pilot / Latest** use the selected local model in `runs/experiments/forecast-v3/` when the model, input hashes and selection record match. Look for **Influencer Intel v3** in the sidebar. Historical replay, previously saved v2 plans, the three-post model, the synthetic demo and the guarded evaluation keep their original forecasters. Keep the model files local. The launcher prepares this experiment automatically. The original model remains the fallback if v3 fails the predeclared checks.

The fixed pilot provided 156,874 training examples. The separate YouNiverse expansion added 177,680 eligible targets from 2,049 creators, for 334,554 total. The training cutoff was 14 April 2019. We allowed results only after seven days, excluded the reserved pilot creators and retained the same 13,064 pilot calibration targets from 21 April through 2 June. The recent ten-post median remains the reference. Version 3 summarizes up to 60 available posts using 43 features, including variation, recent activity and weekday patterns. It weights the longer-history absolute-error predictor at 80% and the nine-feature predictor at 20%. Qwen 0.5B remains unchanged.

On calibration, the previous model scored 1.005305, adding examples alone scored 1.006297, and the longer-history candidate scored 0.977498. That selected the latter before measuring it on 19,757 development posts from 611 creators between 9 June and 3 August 2019. The acceptance rule required lower average log error than v2 and both recent-history baselines, coverage within 78–82%, and width no greater than the original unconditional baseline.

| Forecaster | Mean absolute log error | 80% coverage | Mean log width |
| --- | ---: | ---: | ---: |
| Prior ten-post mean | 1.352416 | — | — |
| Prior ten-post median | 1.044555 | — | — |
| Pilot v2 | 1.015437 | 78.85% | 3.1283 |
| Expanded v3 | **0.996070** | **78.98%** | **3.0442** |

The reduction from v2 was 1.91% in mean absolute error on log(1 + views). The paired error savings were 0.01937 with a 95% creator-block bootstrap interval of 0.01130 to 0.02909 over 1,000 draws. The original unconditional width was 3.6544. The data-only candidate did slightly worse on calibration, so the improvement cannot be attributed to dataset size alone. The same tuning window has been used for earlier model research. These results do not establish better campaign returns, unseen-creator accuracy or final-test performance. Views are cumulative snapshots and can overstate information available on earlier dates.

**Matched Qwen 0.5B comparison.** All 100 sampled tuning posts returned valid guesses. Each request contained the forecast date, up to 60 permitted prior view counts and 43 numeric features rounded to four decimals. Mean absolute log errors on these same posts were 1.006349 for v3, 1.006502 for v2, 1.049827 for the ten-post median, 1.432177 for Qwen and 1.457707 for the ten-post mean. The two trained forecasters essentially tied on this smaller sample. Qwen had no role in selection.

For a downstream check, we held the date, 211 eligible creators, rates, strategy and risk settings fixed. The brief asked for a gaming headset with INR 7 lakh, ten million views, smaller esports creators, at most one popular creator, no betting and no other promotions. With deterministic conflict handling, v3 changed 209 rounded forecasts and nine creators' post counts. The plan went from 51 posts across 19 creators to 40 posts across 16 creators. Both spent INR 6,96,000. No later outcomes were read for this check. This demonstrates that the forecast affects purchases. It does not establish higher campaign returns.

The default launcher already prepares v3. For manual training in a separate checkout, after preparing the public pilot and running `.\.venv\Scripts\python.exe -m planproof.discovery --full` as described below, run these commands from the project folder. Training is local and needs no extra packages. The optional second command uses the local Qwen server on 100 sampled development posts. It sends only numerical history, date and derived features over loopback.

```powershell
.\.venv\Scripts\python.exe -m planproof.forecast_trial
.\.venv\Scripts\python.exe -m planproof.forecast_trial --qwen
.\run_demo.bat --public
```

The experiment directory contains `selection.txt` (pre-set rule), `selection.json` (selection and input fingerprints), `candidate.pkl` (trained model), `result.json` (tuning comparisons) and optional `qwen.json` (matched sample averages). The selection and comparison records reject changes on rerun. The earlier `forecast.json` and campaign replays describe the original experiment.

### What the development checks showed

The expanded public development data includes **4,175 creators and 547,480 posts** from the first 400 MiB of the [YouNiverse metadata archive](https://zenodo.org/records/4650046) by Ribeiro and West, CC BY 4.0. We filtered dates, pseudonymized IDs and assigned topics with title keywords and synonyms. The expansion adds 3,333 creators and 342,100 posts to discovery and replay. The original training input, model and protected evaluation split remain separate.

We compared allocations for seven topic groups in two consecutive 28-day periods beginning 9 June and 7 July 2019. All 56 scenarios were feasible. Each row compares views with the follower strategy using the same spending limit. Actual spend may differ.

| Budget | Wins | Ties | Losses | Median difference in views |
| --- | ---: | ---: | ---: | ---: |
| INR 1 lakh | 12 | 0 | 2 | +37,245.5 |
| INR 2.5 lakh | 10 | 0 | 4 | +97,019.5 |
| INR 5 lakh | 13 | 0 | 1 | +728,438 |
| INR 10 lakh | 13 | 0 | 1 | +1,177,073.5 |
| All | 48 | 0 | 8 | +289,805 |

The biggest loss was cooking in July at INR 2.5 lakh. The plan achieved 831,384 views against 1,634,980 for the follower strategy. The **sunscreen group** included skincare, beauty and makeup. It had 36 and 35 eligible creators. Two June sunscreen budgets lost. The original narrow public comparison at INR 10 lakh tied before the topic revision. The expanded study above used the earlier rules.

The summed difference was +46.17 million views across scenarios. A 1,000-draw bootstrap grouped by creator gave a descriptive 95% interval of +17.40 million to +86.36 million for this sum. Campaigns reuse creators and outcomes across budgets. Only two time periods were observed, the archive prefix is a convenience sample, and the prices are fictional. Later snapshots supply subscriber counts and cumulative views. These totals double-count some posts and cannot measure incremental paid reach.

**Earlier v2 forecasting comparison.** The challengers used 156,874 earlier examples and 15 additional predictors derived from prior posts and calendar dates. We compared mean absolute error on log(1 + views) across 19,757 later development posts. Lower is better.

| Method | Log error |
| --- | ---: |
| Previous ten posts, arithmetic mean | 1.3524 |
| Previous ten posts, median | 1.0446 |
| Original pilot v2 | 1.0154 |
| Expanded histogram gradient boosting | 1.0300 |
| Random forest | 1.0520 |
| LightGBM | 1.0332 |
| CatBoost | 1.0141 |
| Model average in log space | 1.0227 |

The v2 80% prediction interval covered 78.85% of outcomes. CatBoost improved log error by 0.13% on this comparison. We retained the existing lightweight forecaster pending independent validation. On 40 matched cases the v2 model scored 1.030, the arithmetic mean 1.425 and Qwen 0.5B 1.847. The local language model helps with requests and decisions. This small experiment does not establish how these models generalize.

**Warnings.** Across seeds 27, 97 and 143 we injected changes into real development histories in 60 batches of 50 creators. Each ranking flagged ten per batch. The overall audit found 362 of 600 changes, including 31 of 180 spikes, with a 9.92% false-positive rate on 2,400 unchanged histories. The two-week spike ranking found 68 of 180 spikes, with a 17.75% false-positive rate. Use the latter as a review filter. It loses coverage of posting gaps and topic changes. The tests measure artificial anomalies and cannot identify fraud.

### Repeat the development checks

From the project root, after setting up the pilot, run the following commands. The first step reads the existing 100 MiB archive prefix and downloads an additional 300 MiB if missing. The two optional boosting packages are isolated from the dashboard dependencies. You can skip the install to compare only the built-in estimators. Start the local Qwen server first for matched language-model predictions.

```powershell
$python = ".\.venv\Scripts\python.exe"
& $python -m planproof.discovery --full
& $python -m planproof.research
& $python -m pip install --target runs/experiments/packages --no-deps --only-binary=:all: catboost==1.2.10 lightgbm==4.7.0 graphviz==0.21 six==1.17.0
& $python -m planproof.benchmark
```

Development results live in `runs/experiments/`. Read `source.json` for provenance, `replays.json` for each comparison, `warnings.json` for detections and false alarms, and `forecast.json` for the model scores. Each rerun replaces the respective results. The dashboard reads `creators.csv.gz` when the original pilot fingerprint matches. Without it the dashboard uses the original pilot. Keep derived titles local.

### Four-person work plan

| Owner | Responsibility | Next check |
| --- | --- | --- |
| Data and discovery | Source records, topic labels and eligibility | Hand-check a sample of title matches and exclusions across all seven groups |
| Forecasting | Prediction error, calibration and Qwen comparison | Confirm performance on another independent historical period with as-of counts |
| Optimization and audit | Allocation, replay losses and warnings | Investigate the eight losses and test spike recall at a lower false-positive rate |
| Product and testing | Brief entry, comparisons, recovery and accessibility | Repeat the full campaign flow with new users and record where they get stuck |

Prioritize time-accurate outcomes and the losing scenarios first. Next, repeat forecasting and anomaly checks with fresh histories. Change default models and risk rules only when they improve the relevant measures consistently.

## Reports

The historical PDF archive includes supporting attachments and stays local. See [aggregate tuning results](evidence/result.json) and [the matched Qwen comparison](evidence/qwen.json).

For a fresh replay, run these commands in order. Generated files go to `runs/campaigns-120/`. The published PDF remains a snapshot.

```powershell
.\.venv\Scripts\python.exe campaign_replay.py
.\.venv\Scripts\python.exe campaign_report.py
```

## Development comparison

### Historical topic mix experiment

[Download the ten-date comparison](reports/PlanProof-Topic-Mix.csv). The earlier Scout trace, pilot report and saved dominant-topic scores describe the preceding version.

Before scoring we recorded the rule in runs/experiments/topic-mix-rule.txt. Keep only if total training replay views do not decrease and at least one final creator-to-post-count assignment changes. On the last five complete disjoint 28-day training windows the mix gained 321,000 views. All three changes came on February 17, when the mix also spent INR 4,000 more. We kept it before running the five overlapping tuning dates once. Tuning then lost 4,385,359 views (1.88%). The main loss was a June 23 reduction from three posts to two for P06eb32f1baf2, missing 4,334,034 views. This result weakens the evidence for the change.

Each of up to 20 mature posts gets one vote, split equally across its distinct fixed subjects. Missing forecasts and unlabelled posts contribute 1.0. Average these votes before applying the original clipping, 0.35 Balanced weight and conflict rule. The dominant label still drives concentration and shared shocks. Eligibility, topic forecasting, price limits and repair rules stay unchanged.

| Period | Date | Dominant views | Mix views | Difference | Orders changed |
| --- | --- | ---: | ---: | ---: | ---: |
| Training | 2019-01-20 | 10,922,225 | 10,922,225 | +0 | 0 |
| Training | 2019-02-17 | 6,596,820 | 6,917,820 | +321,000 | 3 |
| Training | 2019-03-17 | 11,428,332 | 11,428,332 | +0 | 0 |
| Training | 2019-04-14 | 12,579,991 | 12,579,991 | +0 | 0 |
| Training | 2019-05-12 | 102,660,404 | 102,660,404 | +0 | 0 |
| **Training** | **Total** | **144,187,772** | **144,508,772** | **+321,000** | **3** |
| Tuning | 2019-06-09 | 107,942,522 | 107,942,522 | +0 | 0 |
| Tuning | 2019-06-16 | 107,658,276 | 107,658,276 | +0 | 0 |
| Tuning | 2019-06-23 | 8,688,441 | 4,338,630 | -4,349,811 | 5 |
| Tuning | 2019-06-30 | 7,134,758 | 7,086,893 | -47,865 | 2 |
| Tuning | 2019-07-07 | 1,767,341 | 1,779,658 | +12,317 | 2 |
| **Tuning** | **Total** | **233,191,338** | **228,805,979** | **-4,385,359** | **9** |

We held the January 20 model fixed throughout the training comparisons. It used 112,041 fitting examples through November 25, 2018 and 12,851 calibration examples through January 13, 2019. The tuning comparison used the existing pre-tuning model and archived original purchases. Publication activity precedes each plan and historical results lag by at least seven days. The pilot has later cumulative snapshots, so exact day-of-plan counters cannot be verified. The fixed vocabulary predates this experiment and was shared across both variants. No reserved creator or final date was scored. See runs/experiments/topic-mix-training.json and topic-mix-tuning.json for the purchases and the date-level differences.

### Earlier five-date pilot using one dominant topic

EnCode v2, pages 12 to 16. All results here are tuning diagnostics. The separate 56-scenario expanded study and the PDF archive predate this revision.

First-match tagging missed relevant posts. Every eligible creator was bought on each date, with identical post counts for the full and follower plans. The new vocabulary uses training titles and existing product terms. We retained the brief, INR 1,000,000 limit, pricing, forecast coefficients and optimizer. No changes were selected by comparing replay wins. All alternatives share the same daily pool.

| 2019 start | Pool before / after | Active topics before / after | Scout hits before / after | Full views after | Followers after | Planner without agents after |
| --- | --- | --- | --- | ---: | ---: | ---: |
| June 9 | 10 / 64 | 17 / 104 | 3 / 6 | 107,942,522 | 106,732,854 | 107,909,156 |
| June 16 | 8 / 63 | 17 / 105 | 1 / 5 | 107,658,276 | 106,715,172 | 109,221,852 |
| June 23 | 7 / 58 | 18 / 106 | 3 / 4 | 8,688,441 | 1,646,462 | 8,448,785 |
| June 30 | 8 / 60 | 18 / 104 | 3 / 5 | 7,134,758 | 549,245 | 6,977,945 |
| July 7 | 6 / 62 | 17 / 103 | 3 / 5 | 1,767,341 | 1,649,118 | 1,751,777 |
| Total views | | | | 233,191,338 | 217,292,851 | 234,309,515 |

All three originally scored 213,837,506. The full plan now leads followers by 15,898,487 and trails the agent-free planner by 1,118,177. Both creator-bootstrap intervals include zero. The Scout averages 5.0 hits against 1.6 for prior growth and 2.0 for random. The topic universe changed, so these scores compare different sets of subjects. Removing Trend Scout produced the same total. The five overlapping periods can reuse posts. Later subscriber counts set rates and the follower order. Earlier views use a seven-day delay, but collection dates span multiple days, so the single-snapshot exception needs confirmation.

With the existing pilot and trained model, rerun tuning from the project root.

```powershell
.\.venv\Scripts\python.exe -m planproof evaluate-tuning --mode competition --csv data/pilot.csv
```

The output is runs/competition/scores-v2.json. The two original comparison snapshots are runs/experiments/pilot-before-topics.json and pilot-after-topics.json. The output records the fixed catalog, keyword digest, per-date rankings, purchases, ablations and paired intervals. The reserved cohort and final period were excluded.

### Historical model comparison before the topic revision

| Dataset | Measure | Previous | Revised |
| --- | --- | ---: | ---: |
| Public | Log-ratio MAE | 1.015689 | 1.015437 |
| Public | 80% interval coverage | 79.40% | 78.85% |
| Public | Spikes caught | 5/60 | 10/60 |
| Public | Gaps caught | 29/60 | 29/60 |
| Public | All changes caught | 114/200 | 119/200 |
| Public | Planner views | 213,834,609 | 213,837,506 |
| Public | Follower strategy views | 213,837,506 | 213,837,506 |
| Synthetic | Log-ratio MAE | 0.531449 | 0.529590 |
| Synthetic | 80% interval coverage | 78.28% | 77.92% |
| Synthetic | Spikes caught | 25/60 | 33/60 |
| Synthetic | Gaps caught | 59/60 | 46/60 |
| Synthetic | All changes caught | 164/200 | 159/200 |
| Synthetic | Planner views | 27,159,944 | 25,991,789 |
| Synthetic | Follower strategy views | 11,472,185 | 11,472,185 |

Lower forecast error is better. The paired prediction verdict in each JSON compares the model against the ten-post median. It does not establish significance against the previous model. The public gain is small and coverage fell slightly. Spike recall doubled but the paired-ratio reference still caught 18 spikes. It caught only 53 of the 200 changes overall.

Before the multi-label change, 6 to 10 creators qualified. At INR 1,000,000 both strategies bought the same slots. Both strategies tied. An additional INR 500,000 replay produced 14,553 more views for the planner. The creator bootstrap interval ranged from -833 to +38,951 views, so this was inconclusive. The same post can appear in overlapping weekly windows.

On synthetic data, the planner still beat the follower strategy, but its total views fell compared with the earlier version. Better spike detection came with fewer detected gaps and a lower overall synthetic audit score.

The first expanded model used deeper trees and a time-selected blend. It increased public error to 1.02029. The revision uses equal weights and matched tree capacity. We compared different tree sizes and anomaly weights on tuning data. This makes the numbers exploratory. No official outcomes were used.

## First run on Windows

Install 64-bit Python 3.11 to 3.13. Run the launcher from PowerShell in this directory.

~~~powershell
.\run_demo.bat
~~~

`.\run_demo.bat --public` is an alias for the default. The public pilot uses port 8502. Use `.\run_demo.bat --demo` on port 8501 for synthetic data. To change the dashboard port, append `--server.port=8510`.

The launcher installs the core requirements in .venv, verifies the public inputs, trains missing models and starts Streamlit. It reuses an active local model server or installs the CPU binding and starts Qwen for this session. Stop with Ctrl+C. Independently started servers stay running. Use a fresh environment when switching operating systems or Python versions.

If a download fails, check your connection and rerun the same command. Completed downloads are reused. A public setup error stops startup with a message. If only Qwen or its CPU binding fails, the public dashboard opens in Limited mode. See the manual setup below.

For a hosted team workspace use [the deployment guide](#run-planproof-for-a-team). Never reverse proxy the single-user local launcher.

## Public pilot
YouNiverse v1.1 is a public research archive. Read [the data notes](#public-data-and-limitations) before use. The following optional manual steps build just the original pilot in a separate checkout. The importer downloads about 106 MiB on first use, then reuses local files. Data and names stay outside Git. No API key or scraping. Use only permitted material.

```powershell
.\.venv\Scripts\python.exe import_youniverse.py
.\.venv\Scripts\python.exe -m planproof validate-data --mode competition --csv data/pilot.csv
.\.venv\Scripts\python.exe -m planproof reproduce --mode competition --csv data/pilot.csv
$env:PLANPROOF_CSV = 'data/pilot.csv'
.\.venv\Scripts\python.exe -m streamlit run app.py --server.port 8502
```

For a custom dataset, set PLANPROOF_CSV to its path in a separate checkout. This bypasses the automatic public dataset setup. The pilot uses the gaming headset brief by default. It has limited topic matches. Try the full structured three-topic brief if a narrow natural-language request is infeasible. The latest planning date is the start of the protected period. Both earlier replay windows use only development history. Use a separate checkout for other datasets. Changing data under the same lock is rejected. For a different permitted CSV, follow schema.csv or pass --mapping mapping.json to CLI import and training. Use canonical headers for the UI. All input times are normalized to UTC calendar days.

## Local language model troubleshooting
The public launcher automatically downloads Qwen2.5-0.5B-Instruct Q4_K_M and installs its CPU binding. For manual recovery on Windows x64 with Python 3.13, use the commands below from the root. To supply your own weights, set PLANPROOF_GGUF to their path. Select Refresh local models in the sidebar to rediscover a running server.

```powershell
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu llama-cpp-python==0.3.18
New-Item -ItemType Directory -Force runs
curl.exe -fL https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/qwen2.5-0.5b-instruct-q4_k_m.gguf -o runs/qwen.gguf
.\run_demo.bat
```

An alternative loopback endpoint can provide /v1/models and /v1/chat/completions with JSON schema support. Set PLANPROOF_PORT in the shell, default 8081. The example environment file is documentation only. The server uses a single fixed local model. Costs are zero in external API fees. Hardware cost is unknown. Model calls are logged on generated versions. Responses can be wrong, especially with ambiguous units, campaign exclusions or uncommon topics. Review the stored inputs before approving. Both modes share the English quantity parser in `planproof/quantities.py` and the campaign rules in `planproof/briefing.py`. Only validated values and confirmed settings determine the budget, target, stress settings and booking terms. Limited mode uses manual topic selection for unfamiliar products, deterministic decisions and budget/ID commands. It has no language model. The CLI and scored replay use deterministic conflict rules to keep comparisons repeatable. The guarded final prediction comparison is separate from the optional development benchmark.

## Verification and outputs

Install development tools only when needed with the following command.

~~~powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
~~~

```powershell
.\.venv\Scripts\python.exe -m planproof reproduce --mode demo
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -X utf8 verify_local.py
.\.venv\Scripts\python.exe -X utf8 verify_browser.py
.\.venv\Scripts\python.exe -X utf8 verify_browser.py --public
```

The v3 Windows verification passed 228 tests in 62.24 seconds with the following process-local settings. A previous run reported an access violation during the dashboard test despite passing, and one repeat stalled. The isolated dashboard test passed. The underlying cause is unconfirmed. For a diagnostic run, use a separate PowerShell session.

```powershell
$env:OMP_NUM_THREADS = "1"
$env:OPENBLAS_NUM_THREADS = "1"
$env:MKL_NUM_THREADS = "1"
.\.venv\Scripts\python.exe -B -m pytest -q -o faulthandler_timeout=100 --tb=short tests
```

AppTest requires Windows loopback socket support. If pytest's default temporary folder is inaccessible use --basetemp=runs/fresh-test with a new unused directory. Chrome verification requires installed Chrome and the respective running service. It creates synthetic history including an approval on the demo and an unapproved draft on the pilot. No browser is required for normal CLI use. tested-windows.txt records the environment including optional bindings. For a fresh demo install use requirements.txt. Linux equivalents use python3 -m venv .venv and .venv/bin/python. Install DejaVu Sans with ₹ support. Linux and hosted deployments remain unverified.

In runs/demo and runs/competition find split.json, quality.json, training-v2.json, intel-v2.pkl, scores-v2.json, tuning-v2.pdf and report-v2.pdf. The demo also writes initial and revised CSVs, scenario CSVs and campaign PDFs. Treat pickle files as executable inputs. Use only locally trained artifacts in a trusted folder. Hash checks catch accidental mismatches. Do not replace models or evidence with third-party files.

## Public data and limitations

Manoel Horta Ribeiro and Robert West, YouNiverse v1.1 (2021), [Zenodo record](https://zenodo.org/records/4650046), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), [field descriptions](https://github.com/epfl-dlab/YouNiverse). Retrieved 24 December 2026 according to the Windows environment. No author endorsement. Reuse requires attribution and disclosure of changes.

The import joins df_channels_en.tsv.gz subscribers_cc to the first 104857600 compressed bytes of yt_metadata_en.jsonl.gz. It retains complete lines from October 2017 onward and excludes the final potentially partial channel. The gzip prefix intentionally ends before the archive footer. Channel file MD5 aa4d90892aeaae40089b5825c87607c8 matches Zenodo. Video prefix SHA256 d63fe985b1bc490b6935d722233d4e2856d53221fff0cb98ad4e41855bd91e30. Local source metadata is in data/source.json. The sample is order-dependent, English-skewed and excludes smaller accounts by source design. Public availability does not establish consent for contacting or profiling anyone. Keep raw files, titles and individual LLM responses private.

The importer read 563,415 complete records and wrote 236,386 rows for 939 channels. 598 have 40+ posts, coverage is 746 days, four price bands and 60 observed labels. No additional rows failed CSV checks in this sample. Every post has one snapshot. Collection spans 2019-10-29 through 2019-11-23. The earliest date anchors the 30-day embargo for the entire wave, sacrificing some late history. Subscriber counts collected in October 2019 enter pricing and the follower baseline only. Earlier views are snapshot totals and can overstate what a manager actually knew. The seven-day rule is a challenge approximation. Ask the mentor to confirm this multi-day interpretation at the source lock.

The seed is 27. 94 channels are reserved. Training precedes 2019-06-09, tuning runs from 2019-06-09 until 2019-08-04 exclusive. The protected period runs from 2019-08-04 until 2019-09-29 exclusive. The full file is ingested for hashing and schema inventory. Only development rows and seen creators are returned to ordinary workflows. Raw file possession is not access control. Restrict storage and access separately.

Required CSV fields are creator, date, caption, views, followers and snapshot. Post is optional with a date and caption hash fallback. Use nonnegative integral counts. Duplicate creator/post pairs are excluded in full. Malformed dates, missing values and impossible counts are reported in quality.json. Per-reason counts can overlap. Only a single collection wave within 30 days is supported. Creator and post IDs are pseudonymized. Only aggregates and opaque IDs appear in reports. Omit names, captions, local databases and prompts from submission.

The offline demo uses a separate generated corpus, seed 27, 320 fictional accounts and 144 posts each over 547 possible calendar days. Daily posting gaps, group topics, varying volatility, persistent performance and shared topic changes are simulated. Model inputs never contain generator parameters. Demo results cannot support a claim about public campaigns.

## Architecture and model card

```mermaid
flowchart LR
 A[Public CSV or demo generator] --> B[Schema and immutable split]
 B --> C[Permitted history]
 C --> D[Temporal training and calibration]
 D --> E[Influencer Intel]
 C --> F[Trend Scout]
 C --> G[Campaign Auditor]
 H[Streamlit or CLI] --> I[Brief]
 I --> J[Eligible creators]
 C --> J
 J --> K[Evidence and conflict decision]
 E --> K
 F --> K
 G --> K
 L[Optional local Qwen] --> I
 L --> K
 K --> M[SciPy MILP]
 M --> N[Paired scenarios and repair]
 N --> O[SQLite version and approval]
 O --> P[CSV and PDF]
 N --> Q[Development replay or guarded scoring]
```

### Data discipline
The source lock fixes seed, split dates, topic vocabulary, mapping and fingerprint. The model hash and training metadata are separate. The first 10% by seeded sampling without replacement, rounded to the nearest creator, stay outside all model fitting, calibration and tuning. A single history function handles frames and ordered timestamp arrays. Text and activity use dates strictly before planning. Outcomes require at least seven days. Outcomes are post-level views. Never use likes, comments, identity, follower counts or future captions as prediction inputs.

### Influencer Intel
Sample only targets with ten previous permitted results. Fit a gradient boosted absolute-error regressor on log((views+1)/(median10+1)). The original nine features describe log usual level, spread, latest deviation, recent two-post deviation, earliest deviation, mean deviation, mean posting gap, lag and latest-topic share. A second absolute-error tree uses all 21 features, adding median absolute deviations, short medians and means, extrema, changes in log results, gap and lag statistics, topic transitions and a recency slope. Both use the same permitted history. Average the log predictions equally. A third tree predicts log residual scale for the combined prediction. Time validation holds out the final 49 calendar days before tuning with a seven-day result delay and an embargo on earlier fitting. Validation MAE compares to zero. The same validation residuals calibrate P10 and P90 of signed scaled error. Validation coverage is in-sample for calibration, so report the independent tuning coverage. No tuning rows enter model fitting. Baseline width uses training-target P90 minus P10.

The central estimate is max(0,(usual+1) exp(prediction)-1). It differs from the simulated arithmetic mean. The restricted model sees three earlier results and corresponding history features only. It learns relative to median3. The scorer adds log((median3+1)/(median10+1)) to the prediction and interval endpoints and compares to the ten-post target. No cold-start or official LLM score has been measured here.

### Eligibility and evidence
The original 60 labels in planproof/data.py still supply Intel's primary topic and the brief vocabulary. For planning, planproof/topics.py uses a fixed multi-label vocabulary. A post qualifies once if any of its labels matches the brief. At least 20% of the latest 20 mature posts must match, with ten mature posts minimum. Creators need three publications in the prior 28 days. Excluded substrings in the mature titles veto eligibility. Use the most frequent matching brief topic for exposure and simulation, breaking ties alphabetically. The trend multiplier uses the historical mix below. A word like audio may denote music. Inspect suitability manually.

Trend Scout counts the preceding eight weeks. Require ten posts. Predict next-four volume using 55% recent four, 25% prior four and 20% twice the most recent two. Compare smoothed growth using +5 on each side. Break ties alphabetically and round the fastest fifth up. Page 14 of EnCode v2 assigns random choice 2/10. Use the same fixed tags for previous, forecast and outcome counts. Each title can count once per subject. The 138 fixed subjects include independent topics for Trend Scout beyond the 60 campaign labels.

Auditor reports paired robust log spikes, publication gaps and unfamiliar recent topics. A two-week scan compares clipped log views against up to 16 posts on either side, accounting for the number of candidate windows. The longest gap is weighed against both history length and its neighbors. The maximum of sustained surge, gap and drift scores yields an index. The paired spike remains an explanatory flag. None of these scores estimates a failure probability. Separate fit uses title labels. Twenty independent 50-account draws apply three two-week fivefold changes, three contiguous one-third deletions and four five-post substitutions. Substitute title, topic and views from another creator under an unseen label while keeping target dates and prices. The donor bank includes other eligible source histories, isolated from detection. The benchmark scores the maximum adjacent minimum of add-one result-to-usual ratios. Artificial label changes make switching easier than natural distribution drift. The spike rule misses naturally volatile accounts.

### Decision and simulation
A risk index above .35 with forecast upside or positive growth triggers a disagreement. Local JSON-schema choices cite an evidence ID. Discount multiplies utility by .8, limit by .65 and caps count at one. Balance keeps normal penalties. The model chooses the signal and policy. Code renders the explanation and figures. Limited mode discounts disagreements. Questions require a pool ID. The language model never sets prices, predictions or solver constraints.

Utility gives 70% to central views, 30% to the lower bound to reward equal-reach precision. Reliability can reduce it by 45%. Trend gains and losses are clipped to ±17.5% so a spike cannot dominate reach. Fit supplies up to ten percentage points. Repeat slots lose 4% per extra slot. A smoothed consistency factor weights each slot according to how often the creator published at least that many times in four prior complete 28-day periods. Two extra successful windows temper sparse data. Above 32% topic exposure the base penalty is the smaller of 12% of median utility per rupee and half of the weakest third-slot utility per rupee before repeat penalties in that topic. This prevents the base penalty alone from eliminating an affordable post. Repair candidates can use stronger penalties. These are policy choices. Three ordered binary slots per creator enforce distinct count, budget, cap and mega rules. HiGHS accepts a relative gap of .00001. A second validator checks integer choices.

Both banks use 1,500 keyed scenarios by default. BLAKE2-derived seeds separate stages, topics, creators and slots. Repeating a plan preserves the same trial rows. Default independent misses cost full price and happen on 7% of slots. A shared normal topic shock with log scale .32 and a creator shock sharing half the conditional variance induce dependence. The remaining errors resample scaled training calibration residuals. Total log deviations are clipped to ±4. Weak and exceptional results arise from these tails. These assumptions are illustrative. Mean, median, quantiles, probability of hitting target, worst tenth, unconditional target shortfall, exposed spend and conditional creator loss are distinct outputs.

Try three higher risk penalties and legal additions and single-slot exchanges. Development chooses best worst tenth subject to 95% mean retention. If no alternative passes, the first alternative can still be displayed for rejection. Require 3% higher worst tenth, positive absolute gain and 95% retained mean in both development and separate confirmation. Retain the original on failure. This rule deliberately permits no change.

### Comparisons
Five weekly starts share each day's frozen eligible pool. Buy the earliest subsequent posts in 28 days ordered by date and post key. Misses earn zero. The most-followed comparator makes repeated passes. The planner baseline uses usual and training quantiles, neutral trend, audit and fit scores, and generic scenario errors. Individual removals disable the named signal. The audit contrast corrupts the nearest whole count to 20% with unchanged eligibility, then zeros returns on altered accounts. Compare deltas with 1,000 creator-block resamples, reporting percentile 95% intervals. For prediction the paired statistic sums absolute error savings, while the point MAE is per post. For plans it sums views. A lower bound strictly above zero is required.

The guarded comparator samples up to 100 seen and 100 unseen posts, using a local model with title, date and ten prior views only. Missing and rejected answers are reported separately. Saved private prompts may contain names in source titles. Never submit them. No endpoint receives private creator profiles.

## Run PlanProof for a team

Use one Linux host with local persistent storage and an HTTPS reverse proxy. The local Windows launcher serves a single trusted user. Use host.py for shared access. The hosted entry point forces OIDC even behind a loopback proxy. It starts with synthetic data and structured planning. No paid API is needed.

### Prepare the service

1. Create a dedicated planproof system account and group. Place the source and .streamlit/config.toml under /opt/planproof. Keep source and the virtual environment owned by the administrator. Do not copy your Windows environment, personal databases, raw datasets, models or secrets into the source package.
2. Install Python 3.11 to 3.13 with venv support, DejaVu Sans, Caddy and systemd. From /opt/planproof run the following commands as an administrator.

~~~sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-hosted.txt
install -d -o planproof -g planproof -m 0700 runs
install -o root -g planproof -m 0640 .streamlit/secrets.example.toml .streamlit/secrets.toml
~~~

3. Register the app with an OIDC provider that returns issuer, subject, email and a verified email claim. Register https://your-host.example/oauth2callback using your actual hostname. In .streamlit/secrets.toml replace every example value and list the email addresses allowed to sign in. Use a unique cookie secret from a password manager. Leave the example file free of credentials.
4. Copy deploy/planproof.service to /etc/systemd/system/. Configure the hostname in deploy/Caddyfile and add that site block to Caddy. Ensure DNS points to the host. Only the HTTPS proxy should be reachable from outside. Forward WebSocket connections and do not cache campaign downloads. Limit access to the proxy to your review team.
5. Run systemctl daemon-reload and systemctl enable --now planproof. Reload Caddy after validating its configuration. First sign-in builds the shared synthetic forecast. Use journalctl -u planproof for startup errors.

### Operations and privacy

A verified email on the allowlist is required. The issuer and stable provider subject determine the storage directory. Hosted mode ignores PLANPROOF_DB. Forecasts use a common permitted dataset. Briefs, exports, decisions and approvals belong to the individual campaign history. Keep download links private. Every collaborator has an independent history, with no shared editing. Remove access in the identity provider and the allowlist, then restart the service to end live sessions.

The optional Qwen 0.5B server runs as a separate process on 127.0.0.1:8081. Use the same working directory and follow the local model setup in README.md with a llama-cpp-python build for the host. Inference is serialized. A busy model can be bypassed with Limited mode. Keep port 8081 private.

Back up /var/lib/planproof/users and /opt/planproof/runs with the service stopped or use the SQLite backup API. Each database uses WAL. Keep the data on one machine. Multiple replicas require a different shared persistence layer and session routing.

Before sharing the URL, confirm sign-in, denied access for an unlisted account, isolation between two approved accounts, approval history across restarts and PDF downloads. No external service or identity provider was provisioned in this project.

## Delivery guide

### Team milestones
- Day 3. Present the data notes, runs/competition/quality.json and split.json. Obtain confirmation of the collection-wave rule, dates, gaps, seed, topics and unseen list. Mentor approval is required for changes. No sign-off recorded.
- Day 7. Review runs/competition/tuning-v2.pdf and scores-v2.json. Report adverse comparisons and sparse eligibility. Do not present synthetic estimates as public performance.
- Day 12. Only after team approval, run the competition freeze subcommand with the same --csv and --mode as training. It writes frozen.json for review. Include this file, source and test configuration in the team commit. Store the exact private model and split artifacts safely. Submit the immutable full commit ID before any final invocation. The evaluate-final command requires a clean matching Git HEAD, committed matching hashes, --commit and --submitted, the real CSV, adequate coverage and a local model. It reserves a one-use output directory before reading protected outcomes. Preserve any partial output on failure and seek organizer guidance. Do not tune after final access. The committed frozen.json records the competition artifact hashes. Submit the exact commit ID to the organizers before any final run.
- Day 15. Deliver the reviewed repository, working hosted prototype, report no longer than six pages and two-minute video. The current reports describe development only. No external deployment, recording or submission has occurred.

### Deployment
Use [the hosted deployment guide](#run-planproof-for-a-team) for OIDC sign-in, private per-user SQLite databases and TLS. Local mode is for a trusted single user.

### Two-minute video script
- 0–20 seconds. Open the synthetic studio with `.\run_demo.bat --demo`. “We have 10 lakh for daily sunscreen and must avoid medical claims.” Use the language model sentence button when running, or explicitly show the limited structured path with Daily sunscreen.
- 20–42. Show the spend, central range and allocation. Ask why a currently unselected ID was excluded. For the reproduced structured version use C183. Show its price, historical performance and competing risk evidence.
- 42–70. Open Stress & repair. “All this spend can share a sunscreen shock. One trial in ten falls below P10. Missed posts still cost us.” Contrast the two paired distributions. Explain why a small improvement fails the threshold.
- 70–96. Type “Cut the budget to ₹6,00,000”. Show the ₹2,10,000 cap, disappearance of repeated high-price slots and the exclusion of ₹3,00,000 posts. Compare changed expectations.
- 96–120. Approve the synthetic version, reopen history and export the PDF. Close with the public tuning sample and the inconclusive planner result. Blur local paths and suppress real titles during recording.

### Five-minute presentation
1. Teammate one, 0:00–1:05. Explain the manager's problem, fictional price ladder, public source and prototype brief.
2. Teammate two, 1:05–2:25. Show the split diagram, ten-post target, three-post isolation, MAE, coverage and weaknesses in title matching.
3. Teammate three, 2:25–3:50. Demonstrate conflicting evidence, the optimizer, paired shocks, repair gate and realistic refusal to change.
4. Teammate four, 3:50–5:00. Revise the budget, approve and export. Explain bootstrap uncertainty, poor spike recall and the official evaluation gate.

### Tool disclosure
OpenAI Codex assisted implementation, testing, debugging, source discovery and documentation. PowerShell, Git, pip, pypdf and web search supported setup and review. Python tools include pandas, NumPy, scikit-learn, SciPy HiGHS, threadpoolctl, Pydantic, Streamlit, Plotly, SQLite, ReportLab, Ruff and pytest. Browser verification used Playwright and installed Chrome. Local inference used Qwen2.5-0.5B-Instruct-GGUF through llama-cpp-python. The standalone llama.cpp startup attempt failed. The working endpoint uses the Python binding. Codex is separate from the runtime model. The team must review the output, disclose assistance to organizers and check the v2 appendix before claiming compliance.

## Project status

The original release checks on Windows passed 231 automated tests, 108 synthetic campaigns, 2,400 planner decisions, 18 PDF checks and a local Qwen 0.5B integration run. Hosted sign-in and Linux deployment remain unverified. The 16-page EnCode v2 statement governs the competition. The guarded evaluation uses the frozen original pilot model. The v3 results cover development data alone.

The demonstration uses the real Streamlit dashboard with fictional creator names, assumed prices and deterministic conflict handling. Microsoft Zira narrates the video. ReportLab, Pillow, PDFium, Playwright, Chromium and FFmpeg support production and verification. OpenAI Codex assisted with code, testing, analysis, documentation and the submission materials.
