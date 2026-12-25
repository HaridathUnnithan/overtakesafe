# About the engine: Hari's part, and how it works

## Who did what

**Hari (R Haridath Unnithan) is the repo owner and engine lead.** Hari directed the engine work with Claude, an AI
assistant by Anthropic. **Claude wrote the engine code**, which is why most engine commits show "Claude" as the author.

What Hari did:

- **Set the goal:** find where a two-lane road is unsafe to overtake on, using only free map and terrain data, starting with NH 744
  and then NH 183.
- **Gave the engine design:** a point every 10 m, one check for crests and one for bends, the shorter one counts, then a
  comparison with the IRC distances.
- **Brought the data contract** ([CONTRACT.md](../CONTRACT.md)) that lets the dashboard, report and phone page be built separately.
- **Passed on the team's decisions:** the shared IRC table and the rule for any speed, the values Lakshmi Nandakumar checked
  in the codes, and the request to compare 5 m and 8 m of clear view after the Street View look.
- **Ran the repository:** created it, invited the team, turned on the public phone page and tried it on a phone.

Hari left the remaining technical choices to Claude. The main ones were the exact start and end of each road, 50 km/h for the whole
stretch, checking both directions of travel, how much to smooth the terrain, and keeping 5 m as the main result.

## How it works, in plain words

**The question:** at each point on the road, how far ahead can a driver see, and is that enough to stop or to overtake?

1. **Get the road and the heights.** The road line comes from OpenStreetMap and the ground heights from the Copernicus
   30 m elevation model. (`fetch_data.py`)
2. **Put a point every 10 m.** Each point gets a height, a slope and a curve radius. The heights are smoothed first, because raw
   terrain data has false bumps. (`profile.py`)
3. **Check crests.** Draw a straight line from the driver's eye, 1.2 m up, to an object ahead. If the road rises above that
   line, the object is hidden. The object is 0.15 m high for stopping and 1.2 m high, like a car, for overtaking. (`sight.py`)
4. **Check bends.** Draw a straight line across the bend to the road ahead. If it passes more than 5 m from the centreline, we
   assume that a bank, trees or a wall blocks it. (`sight.py`)
5. **Keep the worst case.** Take the shorter of the two distances, in the worse direction of travel, at the worst point of
   each 100 m segment.
6. **Compare with IRC and suggest a fix.** (`classify.py`)

| The driver can see | Colour | Meaning |
|---|---|---|
| Less than the stopping distance (SSD) | Red | Too fast for the view. Gets an advisory speed |
| At least SSD, but less than the overtaking distance (OSD) | Amber | Can stop in time, but should not overtake |
| At least OSD | Green | Enough view to overtake |

**Example at 50 km/h**, where SSD is 60 m and OSD is 235 m, on long steady bends:

- **Radius 100 m:** the driver sees about 64 m. That is enough to stop but not to overtake, so it is amber.
- **Radius 50 m:** the driver sees about 45 m. That is too short to stop, so it is red. 45 m is the SSD at 40 km/h, so the advisory
  speed is 40.

For a steady bend this is the textbook formula `2 R acos(1 - m / R)`, with radius `R` and clear width `m` = 5 m.

## Assumptions

- **5 m of clear view** to the side of the centreline, everywhere. This is our assumption, not an IRC value, and it matters most.
- **50 km/h design speed** for both whole roads. IRC supports it for the ghat sections only.
- **Ordinary braking.** The IRC distances are used as they are, with nothing added for rain.

## Limits

- **It has no accuracy figure yet.** Claude (AI) looked at the 10 worst NH 744 spots by eye in Street View: 7 were clearly blocked, 1
  partly open, 1 unclear and 1 open, which is a false alarm (km 17.7). No person has checked a spot yet. NH 183 has not been
  checked at all.
- **It does not see individual trees, walls, buildings or parked vehicles**, so the real view can be shorter.
- **It can miss small crests**, because the terrain data has one height per 30 m.
- **It does not model night, rain or fog.**
- **It is a first screening.** An engineer must check each place on site before any paint or sign goes in.

## Questions a judge may ask

**Why is nothing green?** Both roads are winding hill roads, and overtaking at 50 km/h needs 235 m of clear view. IRC:52-2019
itself says that full overtaking distance is largely not feasible on hill roads. It does not prove that overtaking is unsafe
everywhere. The file holds one distance per segment, so a place that should be green can show as amber, as at km 9.6 on NH 744.

**Why 5 m, and what if it is wrong?** It is an estimate, so we ran the engine again with 8 m. On NH 744, 182 of 329 segments are red
at 5 m and 111 stay red at 8 m. Those 111 are the firmest findings. The others need a site check first.

**Do bends or crests matter more?** Bends. Crests are the shorter limit in only 10 of 329 segments on NH 744 and 3 of 556 on NH 183.

**Does the AI decide what is dangerous?** No. Claude helped write the code. The result comes from geometry and the IRC table, so the
same inputs always give the same answer.

**How do you know the code is right?** The tests use made-up roads where the correct answer is known, such as a steady bend
with a formula. That shows the calculation works. It does not show that the real roadside matches our 5 m assumption.

**Can it run on another road?** Yes. NH 183 was added with one block of settings and no code changes. A flat road has not been tried.

More detail and all the numbers are in [README.md](README.md).
