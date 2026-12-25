# Polestar guide contract

NextPolestar registers `guide:polestar` with NextConnectAPI 1.0 for WoW Forever 1.60.1.71619 (interface 16001). Connect handles login and enablement. Each read samples the current step. The adapter keeps no timers, subscriptions or references to previous views.

## Host versions

| Host | Evidence | Expected behavior |
| --- | --- | --- |
| [Polestar-Guides/polestar v0.5.1](https://github.com/Polestar-Guides/polestar/tree/79cbcf04f8bce5496ad9e2faecb8aca1255f2cab) | Tagged source reviewed at `79cbcf04f8bce5496ad9e2faecb8aca1255f2cab`. [The TOC](https://github.com/Polestar-Guides/polestar/blob/79cbcf04f8bce5496ad9e2faecb8aca1255f2cab/addon/Polestar/Polestar.toc#L1-L25) declares 16001. | Read the shared view, localized names and raw sources. |
| Engine without optional `GetGuide` or `Names.Npc` | Legacy Next! fixtures. Other releases unverified. | Use the names and sources available in the view. |
| Missing engine or required getter | Lua fixtures | Report unavailable. |

The adapter checks capabilities on [the Polestar namespace](https://github.com/Polestar-Guides/polestar/blob/79cbcf04f8bce5496ad9e2faecb8aca1255f2cab/addon/Polestar/Core/Init.lua#L10-L11). It imposes no minimum version. Engine functions use dot calls.

## Selecting targets

- Read [Engine.GetStepIndex()](https://github.com/Polestar-Guides/polestar/blob/79cbcf04f8bce5496ad9e2faecb8aca1255f2cab/addon/Polestar/Core/Engine.lua#L16673) and then [Engine.GetStepView(index, true)](https://github.com/Polestar-Guides/polestar/blob/79cbcf04f8bce5496ad9e2faecb8aca1255f2cab/addon/Polestar/Core/Engine.lua#L18340-L18402). A nil index means [no selected step](https://github.com/Polestar-Guides/polestar/blob/79cbcf04f8bce5496ad9e2faecb8aca1255f2cab/addon/Polestar/Core/Engine.lua#L118). That and a step with no eligible goals yield a fresh empty list. A failed required getter, invalid index or malformed view fails the read.
- Visit active and pending goals in order. Use the goal's NPC selection as a pair. Only when both fields are absent can the corresponding `Engine.GetGuide().steps[index].goals[i]` supply the pair. Prefer [Names.Npc(id)](https://github.com/Polestar-Guides/polestar/blob/79cbcf04f8bce5496ad9e2faecb8aca1255f2cab/addon/Polestar/Core/Names.lua#L240-L243) over the supplied name. A kill may fall back to the displayed subject or raw target.
- For collection goals, read [NPC sources](https://github.com/Polestar-Guides/polestar/blob/79cbcf04f8bce5496ad9e2faecb8aca1255f2cab/addon/Polestar/Core/Engine.lua#L8690-L8699) and their `also` alternatives. Only `enemy == false` gives the matching source name and its alternative `explicitFriendly=true`. A different selected NPC receives no override. Kill, collect and use goals also contribute raw `fromNpcs` in order. For use goals this is the only source of names.
- Keep each safe name at its first position and retain its last valid NPC ID. Default to `mob/kill`. Accept, turnin, talk, train, vendor, buy, auction, sethome, getfp and learn promote a name to `npc`. Turnin takes precedence over interact. Core resolves implicit friendly collisions with native targets.
- Those friendly goal types can contribute up to eight `knownSpawns` per name. Keep a positive integer map ID and divide each percentage by 100. Skip invalid coordinates, the zero pair and `f == "e"`. Core handles projection and distance.
- Mark only the first usable candidate of [view.current](https://github.com/Polestar-Guides/polestar/blob/79cbcf04f8bce5496ad9e2faecb8aca1255f2cab/addon/Polestar/Core/Engine.lua#L18512-L18514) with `priorityHint="primary"`, even if it appeared earlier. The shared wrapper handles revisions, errors and the 64-candidate limit.

## Verification

Run `python -m pytest -q tests/test_adapter.py` with pytest and Lupa's Lua 5.1 runtime. Fixtures exercise step changes, optional and required getter failures, secrets, alternate sources and coordinate limits. Live client behavior and taint safety remain unverified. In Forever, switch the current goal, try friendly and hostile sources with matching quest names, check distance ordering, then repeat after combat, guide unload and reload.
