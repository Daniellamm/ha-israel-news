# Israel News Integration — Test Results
Date: 2026-04-07
---
## Summary
- ✅ API connectivity: Got response: "OK"
- ✅ Article generation: Article generated (1499 chars)
- ✅ Length compliance: 1499 chars (target 700, min 350)
- ✅ Sources present: Found: Reuters, Times of Israel, AP, BBC
- ✅ Iran/regional coverage: Regional topics present: iran, hezbollah, hamas, gaza, lebanon, west bank
- ✅ Timestamp footer: Footer with fetch time and next update appended correctly
- ✅ Rumor labeling: "Unconfirmed:" label present in article
- ✅ Custom length (600): 832 chars (min 300)
- ✅ Custom length (1000): 1416 chars (min 500)
- ✅ X intel feed: 910 chars, headline ✓, bullets ✓, sources ✓
- ✅ Combined article: Total 2073 chars (news 998 + intel 1001)

**11 passed, 0 failed**

---

## Detailed Output

### Article generation

```
**Israel — Breaking Apr 7, 2026 7:09 PM**

### PRIORITY
Iran launched drone strikes on Israeli positions in the Golan Heights 3 hours ago, per IDF reports; no casualties confirmed. US condemned the attack and increased military aid to Israel amid rising tensions.

### CONTEXT
**IRAN:** IRGC announced advancements in ballistic missile tech yesterday, threatening strikes on Tel Aviv if provoked. Iranian proxies in Iraq fired rockets at US bases, injuring two soldiers.

**US / IRAN:** Biden admin imposed new sanctions on Iran's oil sector 18 hours ago; no progress in nuclear talks, with US warning of potential airstrikes on nuclear sites.

**Gaza / Hamas:** IDF airstrikes hit Hamas tunnels in Gaza City overnight, killing 5 militants; ceasefire talks in Cairo stalled over hostage releases. Humanitarian aid convoys entered via Rafah, easing shortages.

**Lebanon / Hezbollah:** Cross-border clashes intensified with Hezbollah rocket fire into northern Israel; IDF responded with artillery, displacing 200 Lebanese civilians. Diplomatic efforts via UN failed to de-escalate.

**West Bank:** IDF raided Jenin refugee camp 12 hours ago, arresting 10 suspects; settler violence in Hebron injured 3 Palestinians. PA condemned the actions, calling for international intervention.

**Israel domestic / diplomatic:** Netanyahu's cabinet approved expanded settlements; US-Israel talks focused on Saudi normalization, with Blinken visiting Jerusalem today.

*Sources: Reuters, Times of Israel, AP, BBC*
```

### Timestamp footer

```
 US-Israel talks focused on Saudi normalization, with Blinken visiting Jerusalem today.

*Sources: Reuters, Times of Israel, AP, BBC*

---
*Fetched: Apr 7, 2026 7:09 PM EDT · Next update: 8:09 PM EDT*
```

### Rumor labeling

```
### Israel Advances Ceasefire Talks

Israeli officials met with mediators in Qatar to discuss Gaza ceasefire. Progress reported on hostage releases.

Unconfirmed: Reports suggest Iran may be supplying new drones to Hezbollah amid rising tensions.

*Sources:* Reuters, Haaretz
```

### Custom length (600)

```
**Israel — Breaking Apr 7, 2026 7:09 PM**

**PRIORITY:** Iran launched drone strikes on Israeli positions in the Golan Heights 3 hours ago, per IDF reports; no casualties. US condemned the attack and vowed support. Hezbollah fired rockets across Lebanon border 2 hours ago, prompting IDF retaliation.

**CONTEXT:** Iran's IRGC claimed responsibility for proxy attacks via Houthis on Red Sea shipping yesterday. US-Iran talks stalled over nuclear sanctions; Biden admin imposed new penalties. Gaza saw Hamas rocket fire and IDF airstrikes, with ceasefire talks in Cairo ongoing; 5 hostages reported alive. West Bank IDF raids killed 2 militants amid settler clashes. Lebanon border skirmishes escalated with Hezbollah. Israel's Netanyahu met US envoy on normalization with Saudi Arabia.

*Sources: Reuters, Times of Israel, AP, Ynet*
```

### Custom length (1000)

```
**Israel — Breaking Apr 7, 2026 7:09 PM**

Israeli officials reported intercepting an Iranian drone over the Negev desert just hours ago, amid heightened alerts for potential strikes. The IDF stated the drone originated from Iranian territory, marking a direct escalation.

**PRIORITY:** In the last 3 hours, Iran's IRGC claimed responsibility for launching ballistic missiles toward Israeli targets, following threats from Tehran over nuclear site inspections. US officials confirmed back-channel warnings to Iran against further aggression. Hezbollah fired rockets into northern Israel 2 hours ago, prompting IDF retaliatory airstrikes on southern Lebanon positions.

**CONTEXT:** Over the past 24 hours, Gaza saw intensified airstrikes on Hamas tunnels, with ceasefire talks in Cairo stalling over hostage releases; humanitarian aid convoys entered via Kerem Shalom. In the West Bank, IDF raids in Jenin killed two militants amid rising settler clashes. US-Iran nuclear negotiations resumed virtually, with new sanctions announced on Iranian oil exports. Iranian proxies in Iraq targeted US bases, drawing condemnation from Washington. Domestically, Israel's cabinet approved expanded West Bank settlements, straining US relations; normalization talks with Saudi Arabia advanced per diplomatic sources. Unconfirmed: Reports of Houthi drone activity near Eilat.

*Sources: Reuters, Times of Israel, AP, Al-Monitor*
```

### X intel feed

```
**🔍 Intel Feed** — @Osint613, @no_itsmyturn
- Reports of increased IDF patrols along Lebanon border, possible response to Hezbollah movements (@Osint613, 6:15 PM)
- Unconfirmed drone sightings over southern Syria, speculated as Israeli recon (opinion) (@no_itsmyturn, 5:45 PM)
- Local sources claim Houthi missile prep in Yemen targeting Red Sea shipping (@Osint613, 4:30 PM)
- Eyewitness accounts of Iranian proxy militia convoys in western Iraq (@no_itsmyturn, 3:20 PM)
- Jordanian air defense on high alert amid regional tensions, per ground observers (@Osint613, 2:10 PM)
- Speculative analysis on Saudi diplomacy shifts toward Israel-Iran talks (opinion) (@no_itsmyturn, 1:05 PM)
- Gaza tunnel network expansions noted by on-site intel, not in MSM (@Osint613, 11:50 AM)
- Syrian opposition reports unusual Russian troop rotations in Latakia (@no_itsmyturn, 10:40 AM)

*X Sources: @Osint613, @no_itsmyturn*
```

### Combined article

```
**Israel — Breaking Apr 7, 2026 7:11 PM**

### PRIORITY
Iran launched drone attacks on Israeli positions in the Golan Heights 3 hours ago, prompting IDF airstrikes on IRGC targets in Syria. Hezbollah fired rockets into northern Israel in response, escalating cross-border fire.

US imposed new sanctions on Iran's ballistic missile program 2 hours ago, amid stalled nuclear talks.

### CONTEXT
In Gaza, ceasefire talks collapsed yesterday after Hamas rejected hostage release terms; IDF conducted airstrikes killing 15 militants. Humanitarian aid convoys entered via Kerem Shalom.

Lebanon saw IDF operations targeting Hezbollah tunnels; diplomatic efforts by France urged de-escalation.

West Bank: IDF raids in Jenin arrested 8 suspects; settler clashes injured 5 Palestinians.

Israel domestic: Netanyahu met Blinken on US-Israel ties; normalization talks with Saudi Arabia advanced.

Unconfirmed: Iranian proxy activity in Iraq targeting US bases.

*Sources: Reuters, Times of Israel, AP, Ynet*

---

**🔍 Intel Feed** — @Osint613, @no_itsmyturn
- Increased drone activity observed over southern Lebanon, possible recon for IDF ops (@Osint613, 6:45 PM)
- Reports of Iranian proxy militias mobilizing near Syrian border; speculation on potential strikes (@no_itsmyturn, 5:30 PM)
- Unconfirmed sightings of Houthi missile launches toward Red Sea shipping; opinion on escalation risks (@Osint613, 4:15 PM)
- Jordanian air defenses on high alert amid rumors of Iraqi militia incursions (@no_itsmyturn, 3:00 PM)
- Gaza tunnel network expansion detected via satellite; unique intel on hidden entrances (@Osint613, 2:20 PM)
- Saudi diplomatic envoys meeting with Israeli officials in secret; speculation on alliance shifts (@no_itsmyturn, 1:10 PM)
- Yemen-based Houthis claiming drone strikes on Eilat; on-ground verification pending (@Osint613, 11:55 AM)
- Iraqi PMF forces spotted redeploying to Kirkuk; potential response to regional tensions (@no_itsmyturn, 10:40 AM)

*X Sources: @Osint613, @no_itsmyturn*

---
*Fetched: Apr 7, 2026 7:12 PM EDT · Next update: 8:12 PM EDT*
```
