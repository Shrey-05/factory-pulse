# Weekly Operations Review

Horizon: 2026-W10 to 2026-W17 (8 weeks) | 6 SKUs | 3 manufacturing partners | generated 2026-08-24

## 1. Where the plan stands

| Measure | Result | Target | Status |
| --- | ---: | ---: | :---: |
| Demand coverage | 92.9% | 95% | MISS |
| Commit coverage | 124.2% | 100% | PASS |
| On time in full | 81.2% | 95% | MISS |
| Fill rate | 98.0% | 97% | PASS |
| Network first pass yield | 94.5% | 95% | MISS |

Planned build 697,414 units against demand of 750,724. Backlog leaving the horizon is 53,310 units, $53,066,840 at standard cost.

## 2. What is holding the plan back

| Binding constraint | SKU-weeks | Units short |
| --- | ---: | ---: |
| material:SOC-A19 | 9 | 90,158 |
| material:BATT-4400 | 5 | 52,090 |
| material:DISP-5P8 | 1 | 315 |
| demand | 33 | 0 |

## 3. Production capacity and line loading

| Partner | Site | Avg load | Peak | Peak week | Planned units |
| --- | --- | ---: | ---: | --- | ---: |
| Zhengcheng Precision | Zhengzhou | 95% | 100% | 2026-W14 | 273,488 |
| Ben Cat Assembly | Binh Duong | 81% | 83% | 2026-W12 | 361,003 |
| Vidhata Electronics | Sriperumbudur | 29% | 36% | 2026-W14 | 62,923 |

## 4. New product launch readiness

| Program | Gate | State | Readiness | Planned launch | Exposed launch |
| --- | --- | --- | ---: | --- | --- |
| Halo Pro | PVT | IN PROGRESS | 0.72 AMBER | 2026-05-04 | 2026-05-18 |
| Halo Air | MP-Dual | IN PROGRESS | 0.74 AMBER | 2026-03-16 | 2026-04-13 |
| Orbit Buds 2 | MP | COMPLETE | 1.00 GREEN | 2025-09-15 | 2025-09-15 |

## 5. Manufacturing partner scorecards

| Partner | Site | Grade | FPY | DPPM | OTIF | Avg load |
| --- | --- | :---: | ---: | ---: | ---: | ---: |
| Zhengcheng Precision | Zhengzhou | A | 95.0% | 50,158 | 87.5% | 95% |
| Ben Cat Assembly | Binh Duong | B | 96.0% | 39,757 | 100.0% | 81% |
| Vidhata Electronics | Sriperumbudur | D | 90.6% | 94,414 | 54.2% | 29% |

## 6. Supply chain risk register

| Component | Sources | Max lead time | Risk | Drivers |
| --- | ---: | ---: | :---: | --- |
| SOC-A19 | 1 | 84d | HIGH | single qualified source; 84-day lead time; lead time exceeds the planning horizon; all volume in TW; constrained the plan in 9 SKU-weeks |
| DISP-5P8 | 1 | 49d | HIGH | single qualified source; all volume in CN; constrained the plan in 1 SKU-weeks |
| ACOUS-D2 | 1 | 45d | MEDIUM | single qualified source; all volume in CN |
| BATT-90 | 1 | 28d | MEDIUM | single qualified source; all volume in CN |
| CHG-CASE | 1 | 30d | MEDIUM | single qualified source; all volume in CN |
| CAM-48M | 2 | 63d | MEDIUM | 63-day lead time; lead time exceeds the planning horizon; concentration HHI 0.5444 |
| SOC-A17 | 2 | 70d | MEDIUM | 70-day lead time; lead time exceeds the planning horizon; concentration HHI 0.5445 |
| BATT-4400 | 2 | 35d | LOW | concentration HHI 0.5439; constrained the plan in 5 SKU-weeks |

## 7. Actions

| ID | Severity | Area | Subject | Action |
| --- | :---: | --- | --- | --- |
| ACT-01 | HIGH | Production plan | Horizon coverage | Escalate the constrained commodities and re-cut the input plan |
| ACT-02 | HIGH | Commit risk | Halo Pro | Re-phase the channel commitment or pull in component supply |
| ACT-03 | HIGH | Second source | HP-512-BLK | Open a second-source qualification build for HP-512-BLK |
| ACT-04 | HIGH | Second source | OB2-BLK | Open a second-source qualification build for OB2-BLK |
| ACT-05 | HIGH | Second source | OB2-WHT | Open a second-source qualification build for OB2-WHT |
| ACT-06 | HIGH | Capacity | Zhengcheng Precision (Zhengzhou) | Add a shift or shift mix to a lower-loaded qualified site |
| ACT-07 | HIGH | Quality | Vidhata Electronics (Sriperumbudur) | Hold weekly yield reviews until FPY clears target for 3 weeks |
| ACT-08 | HIGH | Supply chain design | SOC-A19 | Qualify a second supplier for SOC-A19; until then hold 2 weeks of buffer |
| ACT-09 | HIGH | Supply chain design | DISP-5P8 | Qualify a second supplier for DISP-5P8; until then hold 2 weeks of buffer |
| ACT-10 | HIGH | Delivery | Network OTIF | Root-cause the late lines by site and rebuild the ship calendar |
| ACT-11 | MEDIUM | Launch readiness | Halo Pro - PVT | Hold a gate review before 2026-05-04; exposure is 14 days |
| ACT-12 | MEDIUM | Launch readiness | Halo Air - MP-Dual | Hold a gate review before 2026-03-16; exposure is 28 days |
| ACT-13 | MEDIUM | Qualification | Vidhata Electronics (Sriperumbudur) | Hold the dual-source volume floor and add one SKU qualification |
| ACT-14 | MEDIUM | Supply chain design | Region CN | Build a regional contingency plan for the top two commodities |
