# Israel News Integration — Test Results
Date: 2026-04-07
---
## Summary
- ✅ API connectivity: Got response: "OK"
- ✅ Article generation: Article generated (627 chars)
- ✅ Length compliance: 627 chars (target 500, range 350–650)
- ✅ Sources present: Found: Reuters, Times of Israel, Ynet
- ✅ Iran/regional coverage: Regional topics present: iran, hezbollah, hamas, gaza, lebanon, west bank
- ✅ Timestamp footer: Footer with fetch time and next update appended correctly
- ✅ Rumor labeling: "Unconfirmed:" label present in article
- ✅ Custom length (600): 672 chars (range 360–840)
- ✅ Custom length (1000): 1239 chars (range 600–1400)

**9 passed, 0 failed**

---

## Detailed Output

### Article generation

```
**Israel — Breaking Apr 7, 2026 10:04**

**Priority (Last 2-4 Hours):** Israeli airstrikes targeted Hezbollah positions in southern Lebanon at 07:30 today, with reports of multiple casualties. The IDF confirmed the strikes aimed at rocket launch sites.

**Context (Past 12-24 Hours):** In Gaza, Hamas fired rockets toward southern Israel overnight, prompting IDF retaliation. In the West Bank, clashes during a raid in Jenin left two injured. Diplomatically, Israel and the US discussed Iran’s nuclear program in a high-level call yesterday. No notable updates on Iran’s direct front.

*Sources: Reuters, Times of Israel, Ynet*
```

### Timestamp footer

```
n’s nuclear program in a high-level call yesterday. No notable updates on Iran’s direct front.

*Sources: Reuters, Times of Israel, Ynet*

---
*Fetched: Apr 7, 2026 10:04 EDT · Next update: 11:04 EDT*
```

### Rumor labeling

```
**Israel News Update**  
Tensions rise in the West Bank after recent clashes. *Unconfirmed:* Reports suggest a new military operation may be planned near Jenin, though no official statement has been released. Stay tuned for updates.  
*Sources: Local reports, anonymous tips*
```

### Custom length (600)

```
**Israel — Breaking Apr 7, 2026 10:04**

**Priority (Last 2–4 Hours):** Israeli airstrikes targeted Hezbollah positions in southern Lebanon at 07:30 today, with reports of multiple casualties. The IDF confirmed the operation aimed at disrupting rocket launch sites.

**Context (Last 12–24 Hours):** In Gaza, Hamas fired rockets toward southern Israel overnight, with no injuries reported. In the West Bank, clashes in Jenin resulted in two Palestinian deaths during an IDF raid. Diplomatically, Israel and the U.S. held talks on Iran’s nuclear program, with no breakthrough announced. No significant updates on direct Iran front.

*Sources: Reuters, Times of Israel, Ynet*
```

### Custom length (1000)

```
**Israel — Breaking Apr 7, 2026 10:05**

**Priority Update (Last 2–4 Hours):** Israeli Defense Forces (IDF) launched airstrikes on Hezbollah targets in southern Lebanon at approximately 07:30 this morning, following rocket fire into northern Israel. The IDF reports several key infrastructure sites were hit, with no immediate casualty figures released. Hezbollah has not yet responded officially.

**Context (Past 12–24 Hours):** In Gaza, overnight clashes between IDF and Hamas fighters in Rafah resulted in at least 12 Palestinian casualties, according to local health officials, with the IDF confirming the elimination of a senior Hamas operative. In the West Bank, a raid in Jenin early yesterday led to two arrests of suspected militants, with no injuries reported. On the Iran front, no direct strikes occurred, but Israeli officials expressed heightened concern over Tehran’s proxy activities in Syria following intelligence briefings. Diplomatically, a U.S.-brokered meeting with Saudi officials in Riyadh yesterday aimed at regional de-escalation yielded no public agreements. Domestically, protests in Tel Aviv last night called for accelerated hostage negotiations, drawing thousands.

*Sources: Reuters, Times of Israel, Ynet*
```
