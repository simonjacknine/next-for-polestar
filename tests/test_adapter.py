"""Polestar step view fixtures exercised against the Lua 5.1 adapter."""
from pathlib import Path

import pytest
from lupa.lua51 import LuaRuntime


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def lua():
    runtime = LuaRuntime(unpack_returned_tuples=True)
    runtime.execute("""
        NS = {}
        setmetatable(_G, {__index=function(_, key)
            if key == "Polestar" then error("premature host lookup") end
        end})
    """)
    for path in ("Guide.lua", "Adapter.lua"):
        runtime.execute('assert(loadstring(...))("NextPolestar", NS)', (ROOT / path).read_text())
    runtime.execute("""
        setmetatable(_G, nil)
        secret = setmetatable({}, {__index=function() error("read secret table") end})
        function issecretvalue(v)
            return rawequal(v, secret) or v == "Hidden" or v == 99
        end
        view, raw = {goals={}}, {}
        reads = 0
        engine = {
            GetStepIndex=function(...)
                assert(select("#", ...) == 0)
                reads = reads + 1
                return 3
            end,
            GetStepView=function(index, shared)
                assert(index == 3 and shared == true)
                return view
            end,
            GetGuide=function(...)
                assert(select("#", ...) == 0)
                return {steps={[3]={goals=raw}}}
            end,
        }
        Polestar = {Engine=engine}
    """)
    return runtime


def test_probe_is_lazy_and_rechecks_the_host(lua):
    lua.execute("""
        assert(NS.Available() == true and reads == 0)
        assert(#NS.Read({}) == 0 and reads == 1)
        Polestar = nil
        assert(NS.Available() == false and NS.Read({}) == nil)
    """)


@pytest.mark.parametrize("broken", [
    "Polestar = secret",
    "Polestar.Engine = secret",
    "engine.GetStepView = false",
    "engine.GetStepIndex = nil",
])
def test_missing_or_unreadable_engine_is_unavailable(lua, broken):
    lua.execute(broken)
    lua.execute("assert(NS.Available() == false and NS.Read({}) == nil)")


@pytest.mark.parametrize("broken", [
    "engine.GetStepIndex = function() error('index') end",
    "engine.GetStepIndex = function() return 0 end",
    "engine.GetStepIndex = function() return 1.5 end",
    "engine.GetStepIndex = function() return 99 end",
    "engine.GetStepView = function() error('view') end",
    "view = nil",
    "view = secret",
    "view.goals = secret",
    "view.goals = false",
    'view.goals = {[2]={t="kill", status="active", subject="Partial"}}',
])
def test_bad_reads_cannot_reuse_previous_step_or_return_ready(lua, broken):
    lua.execute("""
        view.goals = {{t="kill", status="active", subject="Wolf"}}
        assert(NS.Read({})[1].targetName == "Wolf")
    """)
    lua.execute(broken)
    lua.execute("""
        local ok, rows = pcall(NS.Read, {})
        assert(not ok or rows == nil)
    """)


def test_unselected_and_completed_steps_are_valid_empty_reads(lua):
    lua.execute("""
        view.goals = {
            {t="kill", status="done", subject="Old Wolf"},
            {t="turnin", status="na", npcName="Old NPC"},
            {t="kill", status="skipped", subject="Skipped"},
            {t="goto", status="active", npcName="Location"},
            {t="collect", status="active", subject="Ore", source={kind="object", name="Chest"}},
            {t="turnin", status="pending", npcName="Bad/quit"},
        }
        assert(#NS.Read({}) == 0)
        engine.GetStepIndex = function() end
        engine.GetStepView = function() error("no step selected") end
        assert(#NS.Read({}) == 0)
    """)


def test_view_owns_npc_selection_and_only_current_goal_marks_a_primary(lua):
    lua.execute("""
        Polestar.Names = {Npc=function(id)
            if id == 12 then return "Waldwolf" end
            if id == 13 then return "Wrong NPC" end
            error("translation unavailable")
        end}
        raw = {{npc=12}, {npc=13}, {target="Boar"}}
        view.current = 2
        view.goals = {
            {t="kill", status="pending", subject="Wolf"},
            {t="turnin", status="active", npcName=" Marshal McBride "},
            {t="kill", status="pending"},
            {t="accept", status="pending", npc=14, npcName="Dughan"},
            {t="kill", status="active", subject="Waldwolf"},
        }
        local first = NS.Read({})
        assert(#first == 4 and first[1].targetName == "Waldwolf" and first[1].npcID == 12)
        assert(first[1].scope == "guide" and first[1].intent == "kill" and first[1].entityKind == "mob")
        assert(first[2].targetName == "Marshal McBride" and first[2].npcID == nil)
        assert(first[2].intent == "turnin" and first[2].entityKind == "npc")
        assert(first[2].explicitFriendly == nil and first[2].priorityHint == "primary")
        assert(first[3].targetName == "Boar" and first[4].targetName == "Dughan")
        assert(first[4].npcID == 14 and first[4].intent == "interact")
        assert(not first[1].priorityHint and not first[3].priorityHint and not first[4].priorityHint)
        view.current = 5
        local second = NS.Read({})
        assert(second[1].priorityHint == "primary" and second[2].priorityHint == nil)
        assert(first[1].priorityHint == nil and first[2].priorityHint == "primary")
        assert(view.goals[2].npcName == " Marshal McBride ")
    """)


def test_collect_and_use_prefer_first_safe_creature_never_the_item(lua):
    lua.execute("""
        raw = {
            {fromNpcs={{npcName="Bad/quit"}, {npc=6497, npcName="Astor"}, {npc=3617, npcName="Citizen"}}},
            {fromNpcs={{npc=4700, npcName="Aged Kodo"}, {npc=4701, npcName="Dying Kodo"}}},
            {fromNpcs={{npcName="Citizen"}, {npcName="Other Wolf"}}},
        }
        Polestar.Names = {Npc=function(id) if id == 6497 then return "Localized Astor" end end}
        view.current = 1
        view.goals = {
            {t="collect", status="active", subject="Linen Cloth"},
            {t="use", status="pending", subject="Kodo Kombobulator", npcName="Item"},
            {t="kill", status="pending", subject="Wolf"},
        }
        local rows = NS.Read({})
        assert(#rows == 6 and rows[1].targetName == "Localized Astor")
        assert(rows[1].npcID == 6497 and rows[1].priorityHint == "primary")
        assert(rows[2].targetName == "Citizen" and rows[2].npcID == 3617)
        assert(rows[3].targetName == "Aged Kodo" and rows[4].targetName == "Dying Kodo")
        assert(rows[5].targetName == "Wolf" and rows[6].targetName == "Other Wolf")
        for i, row in ipairs(rows) do
            assert(row.scope == "guide" and row.entityKind == "mob" and row.intent == "kill")
            if i ~= 1 then assert(row.priorityHint == nil) end
        end
        view.current = 2
        assert(NS.Read({})[3].priorityHint == "primary")
    """)


def test_only_explicit_friendly_collect_names_override_native_targets(lua):
    lua.execute("""
        local source = {kind="npc", name="Trader", also="Other Trader", enemy=false}
        view.current = 2
        view.goals = {
            {t="kill", status="pending", subject="Trader"},
            {t="collect", status="active", source=source},
            {t="collect", status="active", source={kind="npc", name="Grell", also="Grellkin", enemy=true}},
            {t="talk", status="active", npcName="Ordinary NPC"},
        }
        local rows = NS.Read({})
        assert(#rows == 5 and rows[1].targetName == "Trader" and rows[1].priorityHint == "primary")
        assert(rows[2].targetName == "Other Trader" and rows[2].priorityHint == nil)
        for i=1,2 do
            assert(rows[i].intent == "interact" and rows[i].entityKind == "npc")
            assert(rows[i].explicitFriendly == true)
        end
        assert(rows[3].intent == "kill" and rows[4].intent == "kill")
        assert(rows[5].intent == "interact" and rows[5].explicitFriendly == nil)
        view.goals[2].npcName = "Different Mob"
        rows = NS.Read({})
        assert(rows[1].intent == "kill" and rows[1].explicitFriendly == nil)
        assert(rows[2].targetName == "Different Mob" and rows[2].intent == "kill")
        assert(rows[2].explicitFriendly == nil and rows[3].explicitFriendly == true)
        source.enemy = true
        assert(NS.Read({})[3].intent == "kill")
    """)


def test_friendly_goals_merge_by_name_and_bound_normalized_spawns(lua):
    lua.execute("""
        view.goals = {{t="kill", status="active", subject="Stoley", map=1, x=50, y=50}}
        for i, t in ipairs({"talk","train","vendor","buy","auction","sethome","getfp","learn","accept","turnin"}) do
            view.goals[i+1] = {t=t, status="pending", npc=7800+i, npcName="Stoley",
                map=215, x=(i-1)*10, y=100}
        end
        local rows = NS.Read({})
        local row = rows[1]
        assert(#rows == 1 and row.intent == "turnin" and row.entityKind == "npc")
        assert(row.npcID == 7810 and row.explicitFriendly == nil and row.priorityHint == nil)
        local points = row.knownSpawns
        assert(#points == 8 and points[1].mapID == 215 and points[1].x == 0 and points[1].y == 1)
        assert(points[8].x == 0.7 and points[8].y == 1)
        points[1].x = 0.9
        assert(NS.Read({})[1].knownSpawns[1].x == 0 and view.goals[2].x == 0)
    """)


def test_bad_locations_and_ids_do_not_corrupt_otherwise_safe_npcs(lua):
    lua.execute("""
        for i, p in ipairs({
            {1,25,30,"e"}, {0,20,30}, {1.5,20,30}, {1,0,0}, {1,-1,50},
            {1,50,101}, {1,0/0,2}, {1,50,math.huge}, {1,"20",30},
            {99,20,20}, {1,99,30}, {1,20,99}, {1,20,20,secret},
        }) do
            view.goals[i] = {t="getfp", status="active", npcName="Pilot", npc=1.5,
                map=p[1], x=p[2], y=p[3], f=p[4]}
        end
        local rows = NS.Read({})
        assert(#rows == 1 and rows[1].targetName == "Pilot")
        assert(rows[1].knownSpawns == nil and rows[1].npcID == nil)
    """)


def test_optional_guide_error_preserves_selected_npc_and_alternative(lua):
    lua.execute("""
        engine.GetGuide = function() error("guide unloaded") end
        view.current = 2
        view.goals = {
            {t="turnin", status="pending", npcName="Wache Byron"},
            {t="collect", status="active", source={kind="npc", name="Bad/quit", also="Grellkin"}},
        }
        local rows = NS.Read({})
        assert(#rows == 2 and rows[1].targetName == "Wache Byron")
        assert(rows[2].targetName == "Grellkin" and rows[2].priorityHint == "primary")
    """)


def test_secret_values_do_not_reach_localizers_or_leak_raw_selections(lua):
    lua.execute("""
        local called = false
        Polestar.Names = {Npc=function(id) called = true return "Unexpected" end}
        raw = {{npc=18, npcName="Stale NPC"}, {}, {}, {fromNpcs={secret, {npc=99, npcName="Kodo"}}}}
        view.current = secret
        view.goals = {
            {t="turnin", status="active", npcName="Hidden"},
            {t=secret, status="active", npcName="Not active"},
            {t="kill", status=secret, subject="Hidden Wolf"},
            {t="use", status="pending"},
            {t="collect", status="active", source={kind="npc", name="Scout", enemy=secret}},
            {t="collect", status="pending", source=secret},
        }
        local rows = NS.Read({})
        assert(not called and #rows == 2 and rows[1].targetName == "Kodo")
        assert(rows[1].npcID == nil and rows[1].priorityHint == nil)
        assert(rows[2].targetName == "Scout" and rows[2].explicitFriendly == nil)
    """)
