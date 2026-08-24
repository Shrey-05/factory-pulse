# Resume bullets and interview material

Every number below comes from an actual pipeline run and is reproducible with
`python3 run_pipeline.py`. Nothing here claims employment, headcount or company data —
it is a project, described as a project. That is what makes it safe to be questioned on.

---

## Projects section — drop-in block

Use four to six bullets. Pick the ones closest to the job description you are answering.

> **FactoryPulse — Manufacturing Operations Planning Engine** | Personal project | 2026
> *Python (standard library only), ~2,800 LOC, 32 unit tests*
>
> - Built a **factory operations planning** engine that converts demand, component supply
>   commitments and OEM line capacity into a weekly committed production plan across 3
>   programs, 6 SKUs and 3 **manufacturing partners**, reaching 92.9% demand coverage and
>   attributing every one of the 53,310 shortfall units to a named constraint.
> - Designed an **input plan prioritisation** model that scores SKUs on five weighted
>   factors — commitment tier, lifecycle phase, channel commitment coverage, contribution
>   and rolling backlog — and allocates constrained components in rank order, replacing
>   judgement calls with an auditable rule.
> - Modelled **production capacity** as OEE- and yield-adjusted line-seconds rather than
>   fixed unit ceilings, exposing a bottleneck site running at 95% average load with 100%
>   peak utilisation and no recovery headroom.
> - Built a **production readiness** scorecard over EVT/DVT/PVT/MP **production builds**
>   that weights exit criteria closure, build attainment, schedule and yield into a launch
>   index, converting a 14-day gate slip into an exposed launch date for a flagship
>   **new product launch**.
> - Scored **OEM operations** across quality, **delivery timelines**, capacity posture and
>   corrective action responsiveness, surfacing a second-source site at 90.6% FPY, 54% OTIF
>   and only 29% loaded — a dual-source strategy that existed on paper but not in the data.
> - Built a **supply chain design** risk register scoring sourcing depth, lead-time exposure
>   and regional concentration (HHI), flagging a single-source 84-day-lead component that
>   constrained the plan in 9 SKU-weeks and cost 90,158 units.
> - Tracked **quality** and **availability** end to end — 94.5% network FPY, DPPM and defect
>   Pareto by site, 16 open CAPAs with aging, 99.2% fill rate and 81.2% OTIF against a 95%
>   target — and generated 14 ranked corrective actions from threshold logic.

---

## Shorter variant — three bullets

For a resume already tight on space:

> - Built a **factory operations planning** engine (Python, 2,800 LOC, 32 tests) that turns
>   demand, component supply and OEM capacity into a weekly committed production plan across
>   3 programs and 3 **manufacturing partners**, attributing every shortfall unit to a named
>   material or **production capacity** constraint.
> - Designed the **input plan prioritisation** and **supply chain design** logic — a
>   five-factor SKU scoring model plus a component risk register covering sourcing depth,
>   lead time and regional concentration — surfacing a single-source component that cost
>   90,158 units across the horizon.
> - Built **production readiness** scoring over EVT/DVT/PVT/MP **production builds** and OEM
>   scorecards spanning **quality**, **availability** and **delivery timelines** (94.5% FPY,
>   81.2% OTIF), generating 14 ranked actions per weekly cycle.

---

## Why these bullets work

Each one follows X-Y-Z — accomplished X, measured by Y, by doing Z — and each carries at
least one number:

| Bullet element | Example |
| --- | --- |
| Power verb | Built, Designed, Modelled, Scored, Tracked |
| Scale | 3 programs, 6 SKUs, 3 partners, 8-week horizon, 2,800 LOC |
| Result | 92.9% coverage, 90,158 units attributed, 14 ranked actions |
| Before/after or gap | 81.2% OTIF against a 95% target; 95% load with no headroom |
| Job-description vocabulary | bolded above, all thirteen terms covered |

They avoid the four things that weaken a project bullet: passive framing ("responsible
for"), unquantified verbs ("worked on"), tool lists with no outcome, and claims the
artifact cannot support.

---

## Interview stories

### "Walk me through a trade-off you made."

The sourcing policy. Pure efficiency logic sends every unit to the fastest, highest-yield
line — in the sample data that is one site, which would run at 100% and leave the second
source at zero. I put explicit dual-source floors in `config.py`, so a defined share of
volume goes to a slower site with lower yield. That costs throughput now. It buys a
qualified, warm second source for the week a single-site event happens. The scorecard then
flags the second site for being under-loaded, which is the model arguing with itself, and
that is the conversation the operations review should be having.

### "How do you decide who gets constrained parts?"

Five weighted factors: commitment tier, lifecycle phase, how much of the ask is a hard
channel commitment, contribution, and accumulated backlog. Backlog matters most — it means
a SKU starved this week climbs the ranking next week on its own, so the model cannot quietly
starve one SKU forever to protect a headline number. The score components stay attached to
the output, so the allocation can be defended in the meeting rather than relitigated in it.

### "How do you know a launch is actually ready?"

Dates passing is not a gate closing. The readiness index weights exit criteria closure
highest, then build attainment, then schedule, then achieved yield against the gate's own
requirement. In the sample data the flagship's PVT is at 39% of planned build quantity with
17 criteria still open, so the index reads 0.72 — AMBER — and the model publishes an
exposed launch date 14 days past the roadmap date. That is the number worth arguing about
before the ramp, not after.

### "What would you change with real data?"

Three things. Cycle times and OEE would come from MES rather than a static table, and would
be distributions rather than points. Component supply would carry supplier confirmation
status, not just committed quantity, since a commitment and a confirmation are different
promises. And I would run the plan as a rolling forecast with weekly re-cuts, then measure
plan stability — how much the plan for a given week churns as it approaches — because
churn is what destroys supplier trust and it is invisible in a single snapshot.

### "What is the weakest part of it?"

Line loading is greedy, not optimal. It walks SKUs in priority order and takes the best
qualified line available, which is fast, explainable and defensible in a review, but it
will not find the globally best mix — a proper LP would beat it on tight weeks. I chose
explainability over optimality because a planner has to defend the output to a partner on a
call. If it were graduating to production I would run the LP alongside it and report the
gap, so the cost of that choice is measured rather than assumed.

---

## Using this on the resume

1. Put it under **Projects**, not Experience. Never imply it was employment.
2. Lead with the two bullets that match the job description's own vocabulary most closely.
3. Link the repository, and make sure `output/ops_dashboard.html` is committed — a
   screenshot of a working artifact does more than a paragraph.
4. Mirror the posting's exact terms where they are true. If a posting says "input plan
   prioritization," use that phrase, not "material allocation."
5. Be ready to open the code. Every claim above is one command away from being checked,
   which is the whole point of building it.
