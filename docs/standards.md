# Sight distance standards for OvertakeSafe

For Hari (engine). Compiled 22 December 2026.

**How this was checked.** The tables, heights and design speeds below were read by eye on the PDF pages of the codes. IRC:73-2023 is the current edition and merges IRC:66-1976 into it, so its values come first.

**Changed since the first version of this file:** SSD at 80 km/h is now 130 m (was 120), ISD is 260 m (was 240), and section 3 now includes the "No Overtaking" sign rule from IRC:73-2023.

## 1. Values to use in the engine

| Speed (km/h) | Stopping, SSD (m) | Intermediate, ISD = 2 × SSD (m) | Overtaking, OSD (m) |
|---:|---:|---:|---:|
| 20 | 20 | 40 | not tabulated |
| 25 | 25 | 50 | not tabulated |
| 30 | 30 | 60 | not tabulated |
| 35 | 40 | 80 | not tabulated |
| 40 | 45 | 90 | 165 |
| 50 | 60 | 120 | 235 |
| 60 | 80 | 160 | 300 |
| 65 | 90 | 180 | 340 |
| 80 | **130** | **260** | 470 |
| 100 | 180 | 360 | 640 |

Sources: IRC:73-2023 Table 5.2 (p. 25) and Table 5.3 (p. 29) [S3]. The 35 km/h row is from IRC:52-2019 Table 6.5 (p. 23) [S4].

**80 km/h:** IRC:66-1976 Table 1 (p. 3) prints 118 m, rounded to 120 m, but its own components add up to 56 + 72 = 128 m. IRC:73-2023 prints 128 m, rounded to 130 m. Use 130 and 260. All other SSD, ISD and OSD design values are the same in both codes [S1].

### Heights

| Check | Driver's eye (m) | Object (m) |
|---|---:|---:|
| SSD | 1.2 | **0.15** |
| ISD | 1.2 | 1.2 |
| OSD | 1.2 | 1.2 |

Sources: IRC:73-2023 cl. 5.2.2, 5.2.3 and Table 5.1 (p. 22) [S3]. IRC:73-1980 Table 14 (p. 18) gives the same [S2].

### Design speed, two-lane National Highways (ruling / minimum, km/h)

| Terrain | Cross slope of the ground | IRC:73-2023 Table 3.2 (p. 8), **use this** | IRC:73-1980 Table 2 (p. 4) | IRC:SP:73-2018 Table 2.1 (p. 14) |
|---|---|---:|---:|---:|
| Plain | up to 10% | 100 / 80 | 100 / 80 | 100 / 80 |
| Rolling | 10 to 25% | 100 / 80 | 80 / 65 | 100 / 80 |
| Mountainous | 25 to 60% | 50 / 40 | 50 / 40 | 60 / 40 |
| Steep | over 60% | 40 / 30 | 40 / 30 | 60 / 40 |

- IRC:52-2019 Table 6.4 (p. 23) gives the same mountainous and steep values as IRC:73-2023 [S4].
- Ignore isolated stretches of different terrain shorter than about 1 km (IRC:73-2023, note to Table 3.1, p. 8).
- IRC:SP:73-2018 is for two-laning **with paved shoulders** [S5].
- Terrain slope is that of the surrounding country across the road, not the road's own gradient, so it can be estimated from the DEM.

## 2. What differs from our sample data format

1. **`required_osd_m` 470 at 80 km/h is correct. `required_ssd_m` 120 is the old IRC:66 value; the current code gives 130.**
2. **`object_height_m` 1.2 is right for OSD but wrong for SSD.** SSD needs 0.15 m. A single object height will overstate the available SSD at crests, which is the unsafe direction. The engine needs two vertical checks.
3. **`design_speed_kmph` 80 is too high for mountainous ghat stretches.** The current code gives 50 ruling and 40 minimum there (40 and 30 in steep terrain). Set it per segment from terrain, or per route with the choice stated in `assumptions`.
4. **The format has no ISD field.** The codes use ISD as the fallback where OSD cannot be provided (section 3). Adding a field changes the shared format, so the whole team must be told first.
5. **`lateral_clearance_m` 5 is our assumption.** No fixed IRC value was found for it. Label it as an assumption.

## 3. When is a stretch "no overtaking"?

The codes contain three thresholds. The choice changes the results a great deal.

| Available sight distance | What the code says | Source |
|---|---|---|
| Safe overtaking distance (OSD) cannot be provided, or visibility is restricted | "No Overtaking" **sign** at the start, on each side of the road, with repeaters at most 400 m apart | IRC:73-2023 cl. 5.4.3 (p. 29) |
| Below ISD (2 × SSD) at summit and horizontal curves | Restrictive **pavement markings** under IRC:35, plus signs on long sections | IRC:73-2023 cl. 5.6.1 (p. 31) |
| Below Minimum Visibility Distance (MVD) | No-overtaking **centre line** | IRC:35-2015 cl. 4.3.4 (p. 13), Table 4.1 (p. 14) [S6] |

Between OSD and ISD, cl. 5.6.1 also says to caution drivers with speed limit signs. The codes do not draw a perfectly clean line between "sign" and "caution" here, so our rule is an interpretation and should be described as one. SSD is the basic minimum on any road (cl. 5.6.1).

**MVD table (IRC:35-2015 Table 4.1, p. 14):**

| 85th percentile speed (km/h) | MVD (m) | Warning Sight Distance (m) |
|---|---:|---:|
| up to 50 | 75 | 120 |
| 51 to 65 | 120 | 180 |
| 66 to 80 | 170 | 240 |
| over 80 | 240 | 330 |

- MVD is measured to an object **1.05 m** above the carriageway (cl. 4.3.5, p. 13), not 1.2 m.
- Between MVD and Warning Sight Distance, a broken warning line is used (cl. 4.4.1, p. 15).
- It uses the speed people actually drive (85th percentile), which we do not have. Using design speed instead is an assumption to state.

**What this means for us.** At 80 km/h the three thresholds are 470 m, 260 m and 170 m. The brief's `no_overtaking` rule (below OSD) can be supported for a **sign**. It does not by itself support a no-overtaking **line**.

**"Double yellow centre line" is not the IRC:35 default for two-lane roads.** Table 4.3 and Figs. 4.5 and 4.6 (pp. 18-19) show a **single continuous line, drawn white** (marking LM23). A double line or ladder hatching can be considered at no-overtaking zones if a road with paved shoulders is wide enough (cl. 4.6.6, p. 19). The figures show yellow double lines for three- and four-lane undivided roads. Yellow does mean "do not cross" in general (cl. 2.6.2 and 3.1.4). Suggested wording for `recommendation`: "Continuous no-overtaking centre line + No Overtaking sign".

## 4. Formulas

**SSD** = 0.278 V t + V² / (254 f), with V in km/h and t = 2.5 s (IRC:73-2023 cl. 5.3.4, p. 25).

| V (km/h) | 20-30 | 40 | 50 | 60-65 | 80-100 |
|---|---:|---:|---:|---:|---:|
| f | 0.40 | 0.38 | 0.37 | 0.36 | 0.35 |

**Grade:** replace f with f + 0.01 G, with G in percent, positive uphill and negative downhill (IRC:73-2023 cl. 5.3.5, p. 26). The code says this must be considered for one-way roads and divided highways. IRC:66 cl. 2.5.2 says not to apply it on undivided two-way roads. Use the table values for our routes.

**OSD assumptions** (IRC:73-2023 cl. 5.4.1, pp. 27-28): the overtaken vehicle travels 16 km/h below design speed; the oncoming vehicle travels at design speed; the oncoming vehicle's component is taken over two-thirds of the overtaking time.

**Sight distance on horizontal curves:** m = R − (R − n) cos θ, where m is the clear distance from the road centreline to the obstruction, R the centreline radius, and n the distance from the road centreline to the inside lane's centreline (IRC:66 cl. 7.2, p. 9). θ = S / (2 (R − n)) in radians, where S is the sight distance along the middle of the inner lane. It assumes a circular curve longer than S.

**Advisory speed from curve radius:** V = √(127 R (e + f)), with side friction f = 0.15 (IRC:73-2023 cl. 6.3, pp. 46-47). Maximum superelevation e on two-lane highways is 0.07, or 0.05 on curves wider than the desirable minimum radius. Using the maximum e assumes the curve is fully banked, so it gives an upper limit. Suggested method (ours, not an IRC rule): take the lower of this and the speed whose SSD fits the available sight distance.

## 5. Where the codes disagree

- **60 km/h.** IRC:SP:73-2018 Table 2.6 (p. 17) lists 180 m minimum and 340 m OSD. IRC:73-2023 gives 160 m and 300 m. The SP:73 figures equal the 65 km/h values. Suggested: use IRC:73-2023 and mention the difference.
- **80 km/h.** IRC:SP:73-2018 and IRC:66 use 240 m for twice the SSD. IRC:73-2023 uses 260 m.
- **Hill roads.** IRC:52-2019 cl. 6.6.2 (p. 23) says OSD is, by and large, not feasible on hill roads and gives no OSD table. Expect most of a ghat section to fall below OSD. That alone is not a finding.
- **Overtaking zones.** IRC:73-2023 cl. 5.4.3 (p. 30) says an overtaking zone should be 5 × OSD long, with a minimum of 3 × OSD. A short green gap between two amber stretches is therefore not a proper overtaking zone.

## 6. Sources

- **[S1]** IRC:66-1976, Recommended Practice for Sight Distance on Rural Highways. https://law.resource.org/pub/in/bis/irc/irc.gov.in.066.1976.pdf
- **[S2]** IRC:73-1980 (the scan is filed as 1990), Geometric Design Standards for Rural (Non-Urban) Highways. https://law.resource.org/pub/in/bis/irc/irc.gov.in.073.1990.pdf
- **[S3]** IRC:73-2023, Geometric Design Standards for Non-Urban Roads (First Revision). The archive has it under the wrong file name. https://law.resource.org/pub/in/bis/irc/irc.gov.in.131.2022.pdf
- **[S4]** IRC:52-2019, Guidelines for the Alignment Survey and Geometric Design of Hill Roads (Third Revision). https://law.resource.org/pub/in/bis/irc/irc.gov.in.052.2019.pdf
- **[S5]** IRC:SP:73-2018, Manual of Specifications and Standards for Two Laning of Highways with Paved Shoulder (Second Revision). https://law.resource.org/pub/in/bis/irc/irc.gov.in.sp.073.2018.pdf
- **[S6]** IRC:35-2015, Code of Practice for Road Markings (Second Revision). https://law.resource.org/pub/in/bis/irc/irc.gov.in.035.2015.pdf
