# Recoil architecture

Recoil is a fast, competitive multiplayer FPS for PC: tight gunplay and loadouts from modern military shooters, short rounds and snappy movement from arena shooters. This document covers the technology choices, how the repository is laid out, and how the systems connect. The phased plan is in [ROADMAP.md](ROADMAP.md).

Phases 1 to 10 (and 9b) exist as code today: movement, the weapon system, loadouts, a firing range to try them in, online matches on a server that owns the match, accounts on a backend that the loadouts and settings follow, every game mode with bots and matchmaking, character cosmetics, progression with challenges and ranked play, sound, effects and settings, friends, parties, chat and ranked seasons, and five maps. Accounts can be switched off with one flag, `GameServices.AccountsEnabled` (they were, during Phase 5 to 7); they are on. Sections that describe later phases say so.

## Technology choices

| Area | Choice | Status |
| --- | --- | --- |
| Engine | Unity 6.3 LTS (6000.3.29f1), URP 17.3, Input System 1.20, C# | In use |
| Input | Unity Input System | In use |
| UI | UI Toolkit (UXML + USS) | In use |
| Netcode | Written for this game: server-authoritative, over UDP | In use |
| Backend API | ASP.NET Core on .NET 10 | In use |
| Database | PostgreSQL 16, through Entity Framework Core | In use |
| Sessions, codes, counters | Redis 7 | In use; queues come with matchmaking |
| Password hashing | Argon2id | In use |
| Game servers | The game itself, started with `-batchmode -nographics -server` | Runs today; containers and a fleet come with matchmaking |

### Netcode: written for this game

The game needs a server that owns the truth, clients that predict their own movement and shooting so input feels instant, and lag compensation so a shot that was on target on your screen counts. Three libraries were considered:

| | Netcode for GameObjects | Photon Fusion 2 | Fish-Networking |
| --- | --- | --- | --- |
| Client-side prediction with rollback | No. Offers "client anticipation", which does not roll back and replay ([Unity docs](https://docs.unity3d.com/Packages/com.unity.netcode.gameobjects@2.7/manual/latency-performance.html)) | Built in | Built in |
| Lag-compensated hit detection | Not provided | Built in | A paid Pro feature ([FishNet docs](https://fish-networking.gitbook.io/docs/guides/features/lag-compensation)) |
| Cost | Free | Free tier, then priced by concurrent users | Free core, paid Pro tier |

**Decision: none of them. The netcode is part of this project.** The simulation was built from the start so that it could be rewound and replayed ([The simulation core](#the-simulation-core)), which is the hard part a library would otherwise provide. What was left to write was a transport, a wire format and the server. In return:

- there is no per-player fee and no account with a third party;
- nothing is a black box: when a shot does not register, every line that decided it is in this repository;
- the whole thing runs in a test, with a real server and real clients, on a simulated bad connection ([How it is tested](#how-it-is-tested)).

The cost is owning it. What a library would have brought and this does not yet have is listed under [Known limits](#known-limits).

### Backend: ASP.NET Core

ASP.NET Core over Node.js, for three reasons:

- **One language.** The game is C#, so code can be shared instead of written twice and kept in sync by hand. Three of the game's own files are compiled into the backend today: the stored loadout format, the rule for merging two copies of it, and the join ticket ([Shared with the game](#shared-with-the-game)).
- **What accounts need is built in.** JWT authentication, rate limiting middleware, data validation and password hashing libraries are first-party or standard.
- **Performance headroom.** Matchmaking and leaderboards are CPU-bound work where it does well.

PostgreSQL holds everything durable (accounts, profiles, loadouts, settings; later inventories, stats, match history). Redis holds everything short-lived (sessions, emailed codes, failed-login counts; later matchmaking queues and parties).

It targets .NET 10, the current long-term-support release: .NET 8 reached the end of its support in November 2026.

## Repository layout

```
fps-game/
├── README.md               How to open and play the current build
├── docs/
│   ├── ARCHITECTURE.md     This file
│   └── ROADMAP.md          The phased plan
├── game/                   The Unity 6 project (client and dedicated server builds)
└── backend/                The accounts API
    ├── README.md             How to run it, configure it and call it
    ├── docker-compose.yml    PostgreSQL and Redis for local development
    ├── src/Recoil.Api/
    │   ├── Auth/               Password hashing, input rules, tokens, sessions, lockout, emailed codes
    │   ├── Data/               Database model and migrations
    │   ├── Email/              Sending email, and its wording
    │   ├── Endpoints/          The HTTP routes
    │   ├── Loadouts/           Storing and merging loadouts
    │   └── Program.cs          Wiring, rate limits, token checking
    └── tests/Recoil.Api.Tests/   The whole API against a real PostgreSQL and Redis
```

### Inside the Unity project

```
game/
├── Packages/manifest.json
├── ProjectSettings/
└── Assets/_Project/
    ├── Shared/             Gameplay rules. Runs on client and server.
    │   ├── Simulation/       Tick constants, input commands, layers, seeded random,
    │   │                     and PlayerSimulation: one player, stepped a tick at a time
    │   ├── Movement/         Character motor, its config asset and state
    │   ├── Weapons/          Weapon and attachment assets, stats, simulator, inventory,
    │   │                     projectiles, combat resolution, catalog, validation
    │   ├── Loadouts/         Stored loadout format, rules, presets, utility items,
    │   │                     perk sets, the utility belt, catalog, validation
    │   ├── Combat/           Health, hitboxes, damage types
    │   ├── Net/              Packets, sockets (UDP and in-process), the connection,
    │   │                     and every message that crosses the wire
    │   ├── Match/            Duel rules and state, the arena as data, player health,
    │   │                     and the interfaces the server reaches the world through
    │   └── Unity/            Those interfaces implemented with Unity physics
    ├── Client/             Everything a player sees, hears or touches.
    │   ├── Controls/         Input System reader
    │   ├── Player/           Local player loop (offline and online), camera, rig assembly
    │   ├── Net/              The client's side of a match: connection, prediction,
    │   │                     interpolation; and how the other player is drawn
    │   ├── Duel/             The duel scene: main menu and account forms, hosting and joining, match HUD
    │   ├── Cosmetics/        The saved look and the Customize screen's preview stage
    │   ├── Online/           The account client, keeping loadouts and settings in step with
    │   │                     the backend, and the services that outlive a scene
    │   ├── Weapons/          First-person weapon models, tracers, projectiles, explosions
    │   ├── Audio/            Sound playback, recorded sounds and synthesis
    │   ├── Loadouts/         The loadout library and where it is saved
    │   ├── UI/               HUD, pause menu and loadout screen logic
    │   ├── Settings/         Player settings
    │   ├── Visuals/          Prototype geometry and materials
    │   └── FiringRange/      The range: layout, targets (the soldier model in training orange over a player's hitboxes), stats
    ├── Server/             The authority: game server, players, lag compensation
    │   ├── Modes/            The rules of each game mode
    │   ├── Bots/             Bot behaviour and navigation
    │   └── Unity/            The components that run a server inside Unity and offer it to matchmaking
    ├── Editor/             Editor tooling (Project Doctor)
    ├── Content/            Data assets: weapons, attachments, utility, perks, presets, movement
    ├── Resources/          UI layout, styles and base materials loaded by path
    ├── Rendering/          URP pipeline assets
    ├── Scenes/             Duel (the main menu and online play) and FiringRange
    └── Tests/EditMode/     Unit tests for the simulation, the netcode and the content
```

Each top-level code folder is its own assembly, and the compiler enforces the direction of dependencies:

```mermaid
flowchart LR
    Client[Recoil.Client] --> Shared[Recoil.Shared]
    Server[Recoil.Server] --> Shared
    Client -. "to host a match" .-> Server
    Api[backend: Recoil.Api] -. "three source files" .-> Shared
    Editor[Recoil.Editor] --> Client
    Editor --> Shared
    Tests[Recoil.Tests.EditMode] --> Shared
    Tests --> Client
```

`Shared` references nothing of ours. It cannot reach the HUD, the camera or the input devices, which is what keeps it runnable on a headless server. `Server` references only `Shared`: it knows nothing about the client and can be built without it. `Client` references `Server` for one reason, so a player can host a match from the menu. That reference is the first thing to cut if ranked play should only ever run on servers you operate.

## The simulation core

The rule everything else follows from: **gameplay advances in fixed ticks, from input commands, into plain state.**

- **Fixed ticks.** Movement and weapons step 60 times a second regardless of frame rate (`SimConstants`).
- **Input commands.** Each tick the simulation reads one `PlayerInputCmd`: move axes, view angles and a set of held buttons. It never reads the keyboard, the mouse or the clock.
- **Plain state.** `MotorState` and `WeaponState` are structs holding everything about a character and their gun. They can be copied, stored and restored. `PlayerSimulation` bundles the motor, the weapons and the utility belt of one player, and `PlayerSimState` is all of its state in one object that can be saved, compared, sent and put back.
- **Seeded randomness.** Bullet spread comes from `DeterministicRandom`, seeded by weapon and shot number, never from `UnityEngine.Random`.
- **Presentation listens, never talks back.** Camera, weapon model, audio and HUD read simulation state and subscribe to its events. Nothing in the simulation depends on them.

Those five properties are exactly what server authority and client-side prediction require: the server runs the same code on the same commands, and a client rewinds to a past state and replays its commands when the server corrects it. The firing range, a client predicting its own player and the server all step the same `PlayerSimulation`.

### One frame of the local player

```mermaid
flowchart TD
    A[PlayerInputReader<br/>samples mouse look every frame,<br/>latches button taps] --> B{Ticks due?}
    B -- "yes, for each tick" --> C[Build PlayerInputCmd]
    C --> D[PlayerMotor.Simulate<br/>run, sprint, crouch, slide,<br/>jump, mantle]
    D --> U[UtilityBelt.Simulate<br/>charges, throw wind-up,<br/>cooldown, recharge]
    U --> E[WeaponInventory.Simulate<br/>switching, then the weapon in hand:<br/>trigger, fire rate, ammo, reload,<br/>ADS, spread, recoil]
    E --> F[For each shot or throw: CombatResolver<br/>bullet, melee strike,<br/>or spawn a projectile]
    F --> P[ProjectileSystem.Step<br/>flight, bounces, fuses, explosions]
    P --> B
    B -- "no" --> G[Present<br/>blend the last two ticks]
    G --> H[FirstPersonCamera]
    G --> I[WeaponViewModel]
    F -. events .-> J[WeaponFx, SfxPlayer,<br/>HudController, RangeStats]
    P -. events .-> J
```

`LocalPlayerController` owns this loop. The diagram shows it offline, where it is also the authority. Online the same loop runs as a prediction, described under [Networking](#networking). Position is blended between the last two ticks so motion is smooth at any frame rate, while view angles come straight from the current frame's mouse input, so aiming has no added latency.

## The weapon system

A weapon is data, and the path from an asset to a hit is the same for all forty of them:

```mermaid
flowchart LR
    WD[WeaponDefinition asset<br/>identity, base stats,<br/>accepted attachments] --> WB[WeaponBuild<br/>weapon + fitted attachments]
    AD[AttachmentDefinition assets<br/>stat modifiers] --> WB
    WB -- ResolveStats --> WS[WeaponStats<br/>final numbers]
    WS --> SIM[WeaponSimulator<br/>decides when a shot leaves]
    SIM -- ShotEvent --> CR{Delivery}
    CR -- bullet --> B[CombatResolver.FireBullet]
    CR -- melee --> M[CombatResolver.MeleeStrike]
    CR -- projectile --> PS[ProjectileSystem]
    PS -- explosion --> X[CombatResolver.Explode]
    B --> HR[HitReport]
    M --> HR
    PS --> HR
    X --> HR
```

- **`WeaponDefinition`** is one asset per weapon: an id, a class, a loadout slot, base stats, the attachments it accepts, and the proportions and sound of its placeholder model. **`WeaponCatalog`** lists them all; a weapon exists for the game once it is in the catalog.
- **`AttachmentDefinition`** is one asset per attachment: a slot and a list of stat changes such as "magazine size x1.34". Because the changes are relative, one suppressor asset fits every weapon that lists it.
- **`WeaponBuild`** is a weapon plus at most one attachment per slot. `ResolveStats` copies the base stats, applies additions and then multipliers, and clamps the result. It is the only place attachment effects become numbers.
- **`WeaponStats`** is a plain class, not a Unity object, so the simulator, the tests and later the server and backend can use it without assets.
- **`WeaponSimulator`** handles every fire mode (automatic, semi-automatic, burst, charge), both reload styles, spread, recoil and timing. It emits `ShotEvent`s and never touches physics.
- **`WeaponInventory`** holds one simulator per slot, so ammo is remembered while a weapon is put away, and times the switch between them.
- **`CombatResolver`** and **`ProjectileSystem`** turn shots into `HitReport`s: bullets that can pierce, melee sweeps, and projectiles with gravity, bounces, fuses and explosions that respect cover.

Adding a weapon or an attachment is therefore an asset and a catalog entry. Code changes only when a weapon needs a behaviour that does not exist yet.

## Loadouts

A loadout is a primary, a secondary, a melee weapon, one utility item and a perk set. It exists in two forms, and one set of rules converts between them.

```mermaid
flowchart LR
    Guest[(loadouts.json<br/>no account)] <--> Store[SwitchableLoadoutStore]
    Cache[(this computer's copy<br/>of an account's loadouts)] <--> Store
    Store <--> Library[LoadoutLibrary<br/>presets, custom loadouts,<br/>which one is equipped]
    Library <--> Sync[LoadoutAccountSync] <-- "POST /v1/loadouts/sync" --> API[(Backend)]
    Presets[LoadoutPreset assets] --> Library
    Library -- LoadoutData --> Rules[LoadoutRules.Resolve]
    Catalog[LoadoutCatalog] --> Rules
    Rules -- Loadout --> Player[LocalPlayerController]
    Panel[LoadoutPanel and quick swap] --> Library
```

- **`LoadoutData`** is the stored form: a name and nothing but ids. It holds no asset references, so it can be written to a file, sent to a server or kept in a database, and still be read after content has changed. A `LoadoutCollection` wraps a player's loadouts with a format version, the id of the equipped one, and a record of recent deletions.
- **`Loadout`** is the playable form: real `WeaponBuild`s, `UtilityDefinition`s and a `PerkSetDefinition`.
- **`LoadoutRules`** is the only way from one to the other. `Resolve` never fails: an unknown weapon, a weapon in the wrong slot, an attachment that does not fit, the same utility item twice or a missing perk set is replaced with a default and noted. The game server runs the same function on every loadout a client sends, so a client cannot equip something illegal by editing its save or its packets.
- **`LoadoutLibrary`** is what the UI talks to: create, rename, replace, delete, equip. It keeps presets read-only, limits custom loadouts to ten, sanitises every edit, and saves after every change. It lives for as long as the game runs (`GameServices`), not per scene.
- **`ILoadoutStore`** is where saving happens. `LocalFileLoadoutStore` writes JSON to the save folder, swapping the file in whole so a crash cannot leave half of one, and sets an unreadable file aside instead of overwriting it.

### Following the account

Phase 3 made loadouts local first, with sync in mind. Phase 5 added the sync, and the format needed only two additions:

- every loadout already had a permanent id and the time it was last changed;
- the collection gained the time the equipped choice was made, and a list of recent deletions. Without the deletions, a loadout deleted on one computer would come straight back from another that still had it.

**One merge rule, in both places.** `LoadoutSync.Merge` decides, for each loadout and for the equipped choice, which copy wins: the newest change. A deletion counts as a change. It is the same source file in the game and in the backend, so the two cannot disagree. Merging is safe to repeat, which makes a retried request harmless. Each change is stamped later than the one it replaces even if the clock stands still, and the backend treats a time from the future as "now", so a computer with a wrong clock cannot win every argument.

**What happens on signing in.** `LoadoutAccountSync` points the library at this computer's copy of that account's loadouts, so they are there at once even offline. Loadouts made without an account move onto the first account to sign in. Then everything goes to the backend and the merged result comes back. After that, every change is sent a moment later. If the backend cannot be reached, changes stay on this computer and go next time. Signing out goes back to the no-account file.

**The backend checks shape, the game server checks legality.** The backend refuses malformed or oversized loadouts but does not know what a weapon is. The game server runs `LoadoutRules` on whatever a player brings to a match, against the game's own content, as it did before accounts existed.

### Utility items and perk sets

- A **`UtilityDefinition`** is a throwable: how many are carried, the wind-up and cooldown of a throw, and the projectile stats of the thrown object. Those are the same stats weapons use, so a thrown grenade and a launched one go through the same `ProjectileSystem`.
- **`UtilityBelt`** simulates the two slots per tick, like `WeaponSimulator` does a weapon. While a throw is winding up the weapon in hand cannot fire. A tap throws as soon as the wind-up is over; if the button is still held then, the throw waits, aimed (`IsAiming`), until it is let go, and nothing is spent until it goes. Being interrupted (a mantle) cancels it either way.
- **The throw arc.** While a throw is in hand, `ThrowArc` (Client/Player) draws where it will go. The path comes from `ProjectileSystem.Predict`, the same steps a projectile in flight takes (gravity, bounces off the world, coming to rest, the fuse), from the eye along the view tipped up by the item's toss, so the drawn arc and the real throw agree tick for tick (a test checks this through bounces off walls and floors). People are not in its way. `ThrowArcPath` lays it out evenly to where it ends, and the drawn line starts at the grenade in your hand and eases into the true path over the first 60% of the throw (at least 4 m), so it rounds over the top and still ends exactly where the throw does: seen from the eye, a throw straight ahead is end on, a single stroke up the screen. The hand is `HeldThrowable` (Client/Player), on the view model: while a throw is in hand the gun goes down and the right hand comes up holding the item itself (its model from Projectiles.bytes, in the closed hand `HandHoldR`, with a sleeved arm from `FirstPersonArms`), draws back through the wind-up, holds while aimed, and swings through as it lets go; the thrown item's picture starts where the hand let it go (`WeaponFx.Hand`, `TakeRelease`, offline at once and online when the server's word comes). It is drawn to be seen on anything, and the same all along: one solid bright line edged in black (`EffectResources.Guide`, see-through blending, not additive), built as a strip facing the eye with a point every 10 cm (`ThrowArcRibbon`), each point exactly as wide as a fixed share of its distance from the eye, so it is the same thickness on screen at the hand as where it lands; it is as bright through a tap's wind-up as while held; and where it ends, lying on the surface, the blast (`EffectResources.Zone`): a faint fill, a bold rim at its radius and a centre dot. Each is drawn twice, the second time only where something is in front of it (the effect shader's `_ZTest` set to Greater) and faintly, so a throw over cover shows where it lands. A fused projectile that runs out of bounces is `Resting`: it is not moved again until its fuse runs out, so C4 stays stuck where it hit and a grenade done rolling cannot sink through the floor.
- A **`PerkSetDefinition`** is a bundle of passive effects: stat modifiers applied to every weapon after its attachments, a movement speed multiplier, and utility bonuses.

### Where each requirement lives

| Requirement | Class | Notes |
| --- | --- | --- |
| Sprint, slide, crouch, jump, mantle | `PlayerMotor` | Tuned by a `MovementConfig` asset. Lean was in the brief and was built, then removed at your request |
| ADS, recoil patterns, spread, fire modes, reload | `WeaponSimulator` | Runs on `WeaponStats` |
| Hitscan and projectile weapons | `CombatResolver`, `ProjectileSystem` | Chosen per weapon by its `ballistics` stat |
| Damage falloff, headshot multipliers | `DamageCalculator`, `Hitbox` | One function used for feedback and authority. Dealt damage is rounded to a multiple of five (`DamageCalculator.Standardize`) |
| Attachments | `AttachmentDefinition`, `WeaponBuild` | Sights, barrels, magazines, grips, stocks, lasers |
| Weapon switching | `WeaponInventory` | Primary, secondary and melee slots |
| Premade default loadouts | `LoadoutPreset`, `LoadoutCatalog` | Six ship with the game |
| Create, edit, rename, save custom loadouts | `LoadoutLibrary`, `LoadoutPanel` | Saved through `ILoadoutStore` |
| One utility item, one perk set | `UtilityBelt`, `UtilityDefinition`, `PerkSetDefinition` | |
| Gun stats | `WeaponRatings`, `WeaponRatingScale` | Six plain numbers, straight from the stats the simulation uses, attachments and perks included. A bar is as long as its number, against the most any weapon for the same slot has |
| Loadouts saved to the account and synced | `LoadoutAccountSync`, `LoadoutSync`, backend `LoadoutService` | Newest change wins, deletions included |
| Quick-swap loadouts between rounds | `HudController` quick swap, `ClientSession.SetLoadout` | In a match the server applies it at the next spawn |
| Hit markers, damage numbers, crosshair, optics | `HudController` | Damage numbers toggle in the pause menu |
| New content without code | Definition assets and catalogs | `LoadoutValidator` checks all of it |
| Server-authoritative play | `GameServer` | Clients send inputs and nothing else that counts |
| Client-side prediction | `ClientSession`, `PlayerSimulation` | Rollback and replay on disagreement |
| Lag compensation (hit rewind) | `LagCompensator` | Capped at 0.3 s |
| Interpolation of other players | `ClientSession.TryGetView`, `RemotePlayerView` | |
| Server checks hits, speed, fire rate, ammo | `GameServer` | By running the simulation itself |
| 1v1, 2v2, 3v3, 5v5 and free-for-all | `GameMode`, `MatchSettings` | Team size and player count are settings |
| Duel (first to five rounds), Team Deathmatch, Elimination, Domination, Hardpoint, Free-for-All, Gun Game | `Server/Modes` | |
| Bots for practice and to fill matches | `BotBrain`, `NavGrid`, `GameServer.BalanceBots` | Three skill levels |
| Private lobbies with custom settings | `DuelUi` host options, `MatchSettings` | Map, mode, size, win limit, bots |
| Casual matchmaking | backend `MatchmakingService`, `MatchmakingClient`, `FleetAgent` | Guests welcome |
| Ranked, levels, unlocks, challenges | `Shared/Progression`, backend `ProgressionService`, `UnlockRules` | Ranked: Duel and Elimination 3v3, verified accounts |
| Kill feed, health, scores, clock, zones, scoreboard | `DuelUi`, `ZoneMarkers` | |
| Character customization, cosmetics only | `CosmeticCatalog`, `CustomizeScreen`, `CharacterLookView` | All free for now; never affects play |

## Networking

One process is the **server**. It holds the only copy of the match that counts. Each player's game is a **client**: it sends what its player is pressing and draws what the server says happened. A client is never asked what it hit, where it is or how much ammunition it has.

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Server
    Note over C: tick 100: read input, simulate at once (prediction)
    C->>S: commands 95 to 100 (each sent six times over)
    Note over S: runs command 100 through the same simulation
    Note over S: a shot? put the other player back where<br/>this client saw them, then trace it
    S-->>C: snapshot: where everyone is, plus your own full state<br/>"as of your command 100"
    Note over C: matches what I predicted for 100? nothing to do.<br/>If not: take the server's state, replay 101 onward
    S-->>C: reliable events: hit confirmed, kill, round over
```

### The pieces

| Layer | Class | Job |
| --- | --- | --- |
| Socket | `INetSocket`: `UdpSocket`, `MemoryNetwork`, `ConditionedSocket` | Send and receive datagrams. The in-process and bad-connection versions exist so the rest can be tested |
| Doors | `HostDoor`, `GuestDoor`, with `JoinCode`, `Stun`, `IMeetingPoint` | Sockets wrapped around the socket above, so that a short code is all it takes to join from anywhere. See [Joining with a code](#joining-with-a-code) |
| Connection | `NetConnection` | Numbers packets and acknowledges them, measures the round trip, and carries two kinds of message: unreliable (sent once) and reliable (resent until acknowledged, delivered in order) |
| Wire format | `NetMessages`, `NetWriter`, `NetReader` | Every message, written and read in one place. The reader never trusts its input |
| Server | `GameServer`, `ServerPlayer`, `LagCompensator` | The authority |
| Rules | `GameMode` and its kinds in `Server/Modes`, `MatchSettings`, `MatchState`, `ArenaLayout` | What the match is: teams, spawns, scoring, when it ends |
| Bots | `BotBrain`, `NavGrid` in `Server/Bots` | Players without a connection |
| Client | `ClientSession` | Connection, prediction, interpolation, and events for the HUD |
| World | `IGameWorld`, `ICharacterBody` | How the server reaches physics. `UnityGameWorld` in the game, a stand-in in tests |

### Joining

A client asks to join; the server answers with a number worked out from the client's address; the client sends it back. Only then does the server create anything for that client. The reply to a request is never larger than the request, and an unanswered request costs the server no memory, so the handshake cannot be used to flood a third party or to exhaust the server with made-up addresses. Every packet after that carries the token the two agreed on.

### Joining with a code

Home routers drop packets from strangers, so a server at home normally needs a forwarded port. A join code does without. Everything about it is in the doors, which are sockets to whatever is above them: the server and `ClientSession` do not know how their packets travel.

1. **The code.** `HostDoor` asks public address servers (STUN, `Stun.PublicServers`) through the game's own socket where that socket is seen from outside, and asks again every 20 seconds so the router keeps the way open. The code is that address and port with 12 check bits, stirred so that neighbours look nothing alike, as twelve letters and digits without I, L, O and U. A slip in typing is caught before anything is sent. With no internet it holds the address on this network instead, and is replaced when the internet returns.
2. **Straight there.** `GuestDoor` knocks at the address in the code, and on this network and this computer too, for friends in the same house.
3. **Through both routers.** Most routers let a stranger in only after somebody inside has written to them. So the guest also leaves a note at a meeting point, `NtfyMeetingPoint` on the public service ntfy.sh, under a topic worked out from the code. The note says where the guest is, sealed with a key from the code. The host sends to that address, which opens its own router, the guest answers, and the two have a way. If the host's address has changed since it made the code, it leaves a note back.
4. **Then** the ordinary handshake above runs over whichever way worked first. `GuestDoor` shows it as coming from the code's address whichever it was.

A door answers a knock only if it carries a tag worked out from the code, with a packet the same size, so it gives strangers nothing and cannot be used to flood anyone. Two routers that both pick a new port for every destination cannot be joined like this; that needs a relay, and there is none.

A dedicated server does the same with `-share-code`. `HostStatus` writes the code, the players and any problem to the file `-code-file` names, which is how the Host Server window (`game/Tools/host-server.ps1`) knows what to show; `-stop-file` and `-parent` let the window end it, also if the window itself is killed.

### Which version this is

`Resources/Updates.txt` lists every version, newest first: a number, a date, a title and what came in it. `GameVersion` reads it for the menu's bottom line and `game/Tools/update.ps1` reads it after building, so both always say the same. Add an entry at the top with each update.

### Prediction

Each tick the client turns its input into a `PlayerInputCmd`, rounds it to exactly what will survive the trip (`NetMessages.Quantize`), simulates it immediately and sends it. Each packet carries the last six commands, so a lost packet costs nothing.

The server runs each command once through the same `PlayerSimulation` and includes the result in its next snapshot to that player, together with the number of the command it had reached. The client kept its own state after every command. If the two agree, nothing happens. If they differ, the client takes the server's state, replays the commands it has sent since, silently, and slides the view to the corrected position over about a tenth of a second.

In the test harness, with client and server stepping identical code, the count of corrections after a round has started is zero, on a clean connection and at 200 ms with 5% packet loss. In Unity it will not be exactly zero: two machines do not always round a float the same way, and the position check allows 2 mm before it calls something a disagreement. The match HUD shows a running count (F3).

### Seeing the other player

Snapshots arrive 60 times a second. The other player is drawn slightly in the past, about two snapshots back and further when the connection is uneven, so there are nearly always two known positions to blend between. If nothing newer has arrived the body carries on in a straight line for up to a tenth of a second rather than freeze.

### Lag compensation

Because the other player is drawn in the past, a client aiming straight at them is aiming at where they were. Each command therefore carries the server tick its player was looking at. When that command fires an instant shot, `LagCompensator` puts every other body back where it was at that tick, the server traces the shot, and puts them forward again. The rewind is capped at 0.3 s, which bounds the advantage a very poor connection can get.

Measured in the harness, firing at a strafing target at about 170 ms round trip: 39 of 39 shots hit with the rewind, 4 of 39 without it.

### Hits the shooter saw

On top of the rewind, the shooter's game reports which players its bullets were seen to hit (`HitClaims`: the command tick, which of that tick's shots, the target and the body part). The server already fired the same bullet from the same command, so it knows exactly where the bullet went; it only checks, with plain geometry rather than the physics engine (`BodyShapes`), that the named target stood across that line at the tick the shooter was looking at, give or take 12 cm plus a little for a moving target (at most 45 cm), and that no wall was in between. A bullet the server's own trace already counted is never counted twice, and a body shot reported as a headshot counts as a body shot. This puts what the shooter saw first: a hit is not lost to the small differences between the picture on screen and the server's record. Every 30 seconds the server logs how many reported hits it accepted and why it turned others down.

The physics hitboxes, the firing range's dummies and this check are all built from one table in `BodyShapes`, a little larger than the bare body so a shot on a helmet or a shoulder pad counts.

### Weapons that break and change hands

Every body has one more hitbox: the weapon in its hands (`HitZone.Weapon`). `BodyShapes.Held` works out its box from the weapon's proportions (a rifle against the shoulder, a pistol held out, a blade tipped up; nothing for bare hands), and `BodyShapes.WeaponFrame` puts it where the soldier holds it: the shoulder pocket, turned with the view's pitch. `BodyPose` carries the pitch and the held weapon, so the physics colliders (`UnityCharacterBody`), the lag-compensation record, the server's check of reported hits and the client's own second opinion all see the same box.

A bullet that meets the weapon stops in it (`CombatResolver.FireBullet`): `PlayerVitals` takes no damage for that zone and asks `WeaponStruck` instead. On the server that rolls `WeaponBreaking.Chance` against the damage the shot would have done (0.1 + 0.006 a point, at most 0.75; `ServerConfig.weaponBreakChance` fixes it for tests) and marks the slot broken. A hit on a weapon is reported like any other (the hit marker, a reported hit), and a reported one is checked against the weapon's box.

At the end of the tick (`GameServer.SettleWeapons`, after every shot and projectile) each player whose weapons changed is rearmed where they stand: what they were placed with, the weapons they took laid over it, less the broken slots, and fists in the melee slot if nothing is left. `PlayerSimulation.Rearm` keeps every weapon that is still carried unchanged where it was (magazine, reserve, a reload under way), so breaking one weapon refills nothing; client and server do it the same way. Then a `WeaponEvent` tells everyone what happened, for the notices, sounds and sparks.

A kill takes the weapon the victim was holding (`GameServer.TakeWeapon`): it goes into the same slot for the killer, fresh, and stays theirs (`ServerPlayer.Taken`) until they go down; a spawn lays it over their own loadout, so a round won carries it on. `GameMode.WeaponPickups` turns this off for Gun Game.

### A second opinion on every bullet

The client traces its own bullets with the physics engine (`Hitscan`). When that trace reports nobody, the same question is put to plain geometry before the shot is called a miss: `ShapeTargets` holds every body our bullets can meet on this client (the range's targets, other players as drawn), each as a pose and the `BodyShapes` table, and is searched only as far as the bullet got, so a wall still shields whoever is behind it. On the range a body found that way takes the damage; in a match it becomes a hit claim like any other. The two agree whenever the physics engine sees the hitboxes, so normally this adds nothing; it is there so that a layer, a collider or a physics setting gone wrong costs a warning in the log (once) instead of every shot in the game.

Nothing that listens to the local player may stop the simulation either. `LocalPlayerController` raises every event (shot fired, hit confirmed, reload, landing) through a guard: a listener that throws (an effect, a sound, the HUD) is logged and skipped, the tick completes, and the view is drawn. Without that, one broken effect on the fire event would leave the weapon's cooldown unset and the frame undrawn, which shows up as shots that do nothing and a view that will not turn. The view's angles are checked for not-a-number before they reach the camera, and mouse movement is read straight from the mouse (`Mouse.current.delta`) rather than through an action.

The firing range starts with a self-check: one test bullet, traced both ways at the nearest target, with the result in the log. **F3** shows what the last bullet did and the last fault, if any.

Projectiles are not rewound. They are launched when the server runs the command, fly in server time, and everyone is shown the same flight.

### What the server refuses

There is no separate anti-cheat pass; the server simply does not ask the client for anything it could lie about.

| A modified client tries to | What happens |
| --- | --- |
| Move faster | The server moves the player itself, from the buttons held |
| Run its game faster than real time | Each player earns one command per server tick, with a small allowance saved up for hiccups. Extra commands wait, then are dropped. Tested: a client running at double speed travels no further |
| Fire faster, or without ammunition | The server runs the weapon itself |
| Claim a hit | Clients do not report hits. The server traces every shot, with spread drawn from the same seed |
| Rewind further than it should | The view tick is clamped to the last 0.3 s |
| Report hits that did not happen | Each is checked against the server's own copy of the bullet, the target's recorded position and the walls |
| Equip something it should not have | `LoadoutRules` replaces it, as it would on loading a save |
| Send malformed or hostile packets | `NetReader` fails closed: a bad length, a number that is not a number or a truncated message is dropped. Tested with several thousand random packets and messages |
| Learn the opponent's ammunition or cooldowns | Only a player's own snapshot carries their full state |

What this does not stop is a client that reads its own memory to see through walls or aim for the player. That needs a different kind of defence and is noted in the roadmap.

### Game modes

The server knows how to run players; the rules of the match belong to a `GameMode`, created from the `MatchSettings` the server is given. Every mode follows the same outline (warm-up, a short wait for latecomers once there are enough players, countdown, play, round end, match end, a fresh match) and fills in what differs:

| Class | Modes | What it decides |
| --- | --- | --- |
| `RoundMode` | Duel, Elimination | Rounds with no respawns. A round ends when a side is wiped out, or on time (more players left, then more health). Sides swap ends each round |
| `RespawnMode` | Team Deathmatch, Free-for-All | Respawns after a delay; first to the score limit, or ahead when time runs out |
| `ZoneMode` | Domination, Hardpoint | Capture zones from the map. Domination: three zones, taken faster with more players, pushed back before they change hands, a point a second each. Hardpoint: one zone at a time, moving on a timer, a point a second for a lone holder |
| `GunGameMode` | Gun Game | A ladder of weapons. A kill rearms the killer on the spot; the knife sets the victim back |

Teams are 0 and 1; a mode without teams gives everyone `Teams.None` and names a player as the winner instead of a team. Teammates cannot hurt each other (`PlayerVitals.CanBeHurtBy` asks the mode), and shots pass through them. A respawn picks the spot furthest from living enemies and avoids any an enemy can see. The whole `MatchState` is sent whenever it changes; zones and each player's kills, deaths and score ride in every snapshot.

Gun Game changes a player's weapons without killing them. Both ends restrict a loadout the same way (`MatchLoadouts`: a mask of usable slots), and a rearm counts like a spawn, so the client drops predictions made with the old weapon and takes the server's next word on the new one.

The countdown is the one place prediction needs care. The server ignores movement and fire until the countdown ends, and a command sent now arrives a little later, so the client releases its own controls when a command sent *now* would arrive after the countdown, not when its own screen says zero. Everyone starts moving at the same server tick whatever their ping.

A loadout change sent mid-life is checked and held, and applied when the server next places that player.

### Bots

A bot is a `ServerPlayer` with no connection and a `BotBrain`. Each tick the brain produces an input command, and the server runs it through exactly the same simulation as a person's, so a bot cannot do anything a player cannot. The server adds bots when the rules ask for them and at least one person is playing, and drops one (from the bigger team) whenever a person needs the place.

- **Navigation.** `NavGrid` cuts the map into half-metre cells from the same block list the collision is built from: the height a player would stand at, or blocked if a body would not fit. Neighbouring cells connect as a walk, a climb (jump and mantle, up to 1.45 m) or a drop. A* finds a path, and the path is straightened wherever a level straight walk works.
- **Seeing.** Every few ticks: enemies inside its field of view (or very close, or who just hurt it), with a clear line of sight. It goes on with what it was doing until it has taken them in, which takes longer for somebody off to the side or far away.
- **Aiming** (`BotAim`, which knows nothing of the world and is tested alone). Late eyes: it aims at where the target was 0.1 to 0.25 s ago and makes up for part of the difference, so a change of direction throws it. A hand with weight: a damped spring with a top speed, which overshoots a big turn a little, never holds quite still, jumps when shot and settles with time. A finger that waits to be sure, shoots shorter bursts further away, taps at a human pace and lets go a moment after losing sight.
- **Moving.** In a fight it stands, strafes, crouches or closes in, and thinks again every second or two; normal and hard ones with little nerve hide when hurt or loading, though not for long. With nobody to fight it goes for the objective (a zone that is not its team's, the active hardpoint) or for where it guesses the nearest enemy to be, metres out. It runs for a while and walks for a while, looks along its path a few steps ahead with a glance to one side now and then, and keeps its gun on the place where it lost somebody. If it is stuck it jumps, picks a new path, and in the end a new goal.

Skill (easy, normal, hard) sets all of these times and errors; each bot also has a steadiness and a nerve of its own. Measured by running whole matches of the real server against a stand-in for physics: every mode on every map plays through with nobody stuck for more than five seconds or falling out, and the hard bots of version 26 come out about level with the normal ones before it, which beat the new normal ones by three to one.

### Matchmaking

```mermaid
sequenceDiagram
    participant G as Game (Find match)
    participant B as Backend
    participant S as Dedicated server
    S->>B: register (fleet key), then check in every few seconds
    G->>B: guest pass, then join the "tdm" queue
    loop every second
        G->>B: how is my search?
    end
    Note over B: matchmaker: enough players, or waited long enough,<br/>and a free server on the same version
    B-->>G: matched: server address + join ticket for match M
    B-->>S: on its next check-in: play match M, Team Deathmatch
    Note over S: switches rules and map, admits only tickets for M
    G->>S: connect with the ticket
```

The backend keeps queues, tickets and the fleet in Redis, and runs the matchmaker once a second under a lock, so several API processes can share the work. The playlists (one per mode, with its size and the fewest people it starts with) are a shared source file, `Shared/Match/Playlists.cs`, compiled into the backend. A matchmade server is given a match id, and checks it in each join ticket, so nobody can walk into a match they were not sent to. On the game side, `MatchmakingClient` does the queueing and `FleetAgent` is the dedicated server's side.

### One process, two worlds

When a player hosts from the menu, a server and a client run in the same process and their bodies must never touch. The server's capsules and hitboxes live on their own two physics layers (`GameLayers.ServerCharacter`, `ServerHitbox`), the level's collision is shared, and server code switches the masks while it runs. The hosting player's client still talks to its own server through a UDP socket and is predicted and corrected like any other.

### How it is tested

`Shared`, `Server` and `ClientSession` never touch a scene, so the tests run a real `GameServer` and real `ClientSession`s in one process, joined by `MemoryNetwork`, with `ConditionedSocket` adding delay, jitter, loss and duplicates. That covers connecting, prediction on good and bad connections, lag compensation with and without the rewind, a best-of-five played through, round timers, projectiles and utility, loadout checks, a speed hack, random and hostile packets, leaving, timeouts and a full server. One test does the same over real UDP sockets on the loopback address.

The modes have their own: bots filling and giving up places, twelve players in one snapshot, friendly fire, Team Deathmatch and Free-for-All to their limits, Elimination rounds, Gun Game's rearming without prediction errors, capturing and contesting zones, Hardpoint's rotation, a matchmade server refusing tickets for other matches, paths between every spawn on every map, and bots playing whole matches. An end-to-end test runs the game's matchmaking client as two guests against the real backend and ends with both in the server it chose.

The tests that need the stand-in physics world are not in the Unity project, because that world replaces `UnityEngine`. The ones in `Tests/EditMode` cover the layers below: packet buffers, the connection (including 40% loss and sequence wrap-around), every message, and the arena's symmetry and spawn points.

### Known limits

- **No encryption.** Game traffic is not encrypted. A server given the backend's ticket key knows who each player is, but the packets after that are protected only by the connection token. Fine on a LAN and for testing; before public play the traffic should be encrypted, with a key handed out alongside the ticket.
- **No NAT traversal or relay.** To host a private match over the internet the host forwards a UDP port. Matchmade games run on dedicated servers on public addresses and do not have this problem.
- **A fixed fleet.** Dedicated servers are started by hand and offered to matchmaking; nothing starts more when they are all busy yet.
- **IPv4 only.**
- **Snapshots are sent whole**, sixty times a second, but packed: about 300 kbit/s for each player in a twelve-player match. A player's own state goes exactly, with zero values left out (`NetWriter.WriteSparseFloats`) and small whole numbers in a byte or two (`WriteVarInt`); other players' speeds, angles and eye height go to a hundredth, since they only draw them. Delta compression against acknowledged snapshots would cut it further for larger matches.
- **A player's own projectiles appear when the server launches them**, one round trip after the trigger. The shot sound and recoil are immediate.
- **Players pass through each other.** It keeps prediction independent of where the opponent is.


## Social

Friends, blocks and reports live in PostgreSQL; presence, parties, invites and party chat live in Redis, where they fade by themselves. The game checks in with one call (`POST /v1/social/poll`, every 3 s in the menu and 8 s in a match) that both marks the player online and returns everything the social panel shows.

| Piece | Where | Job |
| --- | --- | --- |
| Friends, blocks, reports, parties, party chat | backend `SocialService` | The rules: friends only by mutual consent, blocks end friendships and stop requests and invites, reports rate-limited, a party of one ends, lead passes on, members whose game stops checking in drop out |
| Party matchmaking | backend `MatchmakingService` | A party is one ticket carrying every member. Members can read it and each gets a join ticket in their own name; the matcher puts each party whole on one side (and then fixes everyone's side, so nobody arriving first takes the party's places). Ranked refuses parties |
| Seasons | backend `Seasons`, `ProgressionService` | Season number from a fixed first start and length; a rating from an earlier season is soft-reset the next time it is used, and its finish written to `season_results` |
| Chat text | `Shared/Social/ChatText.cs` | Cleaning (control and invisible characters, length) and the strong-language filter, shared by the game, its servers and the backend |
| Match chat | `NetMessage.Chat` / `ChatLine`, `GameServer.OnChat` | Cleaned and rate-limited on the server (a burst of five, then one every 1.5 s), sent to everyone or the team. The filter and muting are each player's choice, on their own screen |
| Who is who | `PlayerInfoMessage.AccountId` | Each player's account (when a ticket said so), for blocking, friending and reporting from a match |
| In the game | `SocialClient`, `SocialPanel`, `PlayersScreen`, `ReportDialog`, `DuelUi` chat | Shows what the backend says; follows the party leader's search into the match |

## Maps and bots

Maps are data (`ArenaLayout`): boxes, spawns for each side and for Free-for-All, zones and hardpoints. Building helpers (`Steps`, `Room`, `Mirrored...`) keep them symmetric through the centre. Tests check every map: every spawn and zone stands on a floor with room above it, and the bots' navigation grid reaches all of them. The grid is a height map, so a map has one walkable level at any point (roofs above head height are fine) and climbs in 0.3 m steps.

Bots fall back to the nearest walkable spot the threat cannot see (rings of candidates, nearest first, one line check each) when badly hurt or reloading, and share sightings through `TeamSightings`; a bot with nothing to do heads for the freshest sighting, and the first sighting of an enemy is called out in team chat to the people on the team (`GameServer.SayToTeam`), at most every twelve seconds per bot. Private match weapon rules (`WeaponRules`) swap whatever a loadout has that the rule does not allow, and remove slots through the same slot masks Gun Game uses.

## Sound

Gunshots, reloads, footsteps, body hits and explosions are real recordings under `Resources/Audio` (cut from CC0 libraries by `art/audio/build_sounds.py`; `art/audio/README.md` lists the sources). Each weapon's audio profile names its set (`recording`), its pitch (`recordingPitch`) and whether its suppressor is built in (`recordingSuppressed`). `RecordedSounds` loads a set's takes (`near1..`, `far1..`), turns them into the synthesiser's format (one channel, 44.1 kHz) and pitches, suppresses or muffles them as asked (`RecordingProcessing`, plain arrays so it is tested outside Unity). Everything else, and anything whose recording is missing or cannot be read, is generated in code (`SfxSynth`). `SoundBank` makes and keeps the clips, trying recordings first; its `Sfx` list is the catalogue.

Where a weapon has no recording, and for impacts and the sounds around them, `GunshotSynth` makes the sound, which builds each one the way the real thing is made: the muzzle blast as a Friedlander pressure pulse (its length sets how big the gun sounds), a rifle round's supersonic N-wave crack, the roar of the propellant gas, a low punch that drops in pitch, the bolt or slide cycling a moment later, and the arena answering with early echoes and a reverb tail (four damped comb filters and two all-passes). Each weapon's class and audio profile choose the recipe; a suppressor swallows the blast and leaves the action audible. There are three takes of every shot so a burst never repeats one sound, and a distant version for gunfire more than 45 m away: duller, mostly echo, with a rifle's crack arriving well before its boom. Bullets striking the level crack and scatter grit (and now and then ricochet), a confirmed hit lands with a dull smack where it struck, spent cases ring on the floor after your own shots, and each part of a reload is heard as the hands do it (`SoundBank.Of` gives a `HandlingCue` its sound): the magazine out and in, the bolt back and forward, a round pushed in, a cover or cylinder opened and shut. A loadout's gunshots are made when it is equipped, about 10 ms a take.

| Piece | Job |
| --- | --- |
| `SfxPlayer` | On the player's camera. Flat voices for our own sounds; twenty voices out in the world for everyone else's, each with distance falloff and a low-pass filter that closes with distance and much further when a wall is in the way (one line check per sound) |
| `FootstepTimer` | Steps from speed, stance and whether a body is on the ground: longer strides and louder steps the faster it goes, almost nothing crouched. Used for us (quietly) and for every other player (`RemotePlayerView`) |
| `UiSounds` | Menu clicks and hovers (`Attach` hooks a whole screen), countdowns, objective chimes. Its own object, kept across scenes |
| `StudioIntro` | The film the game opens with, drawn live by `Resources/Shaders/StudioIntro.shader` into a texture on the topmost UI document, and kept in step with `Resources/Audio/Intro.ogg`. The guns' part is a list of cuts (`CUTS` in `art/intro/build_intro.py`: which picture, when it fires, how close, how tilted), each shorter than the last; the shader and the sound are both made from it. It ends by pulling back from the wall RECOIL hangs on into the menu's room (below), leaving the word exactly over the home page's title (`DuelUi.Title`), which is the same picture; `DuelUi.Offstage` keeps the menu's buttons off the screen until then. The timing, the letters, the sound and the title's picture are made by `art/intro/build_intro.py`, and the guns by `art/intro/render_guns.py` from the game's own models; `art/intro/preview.py` runs the same shader code in a browser, with a stand-in for the menu's buttons (`art/menu/menu.html`), and saves frames or a video |
| `MenuRoom` | The armoury behind the main menu, drawn live by `Resources/Shaders/MenuRoom.shader` into a texture while the menu is up. `art/menu/build_room.py` renders it from the game's own soldiers and guns, as light and not as finished pictures: the bare room, the two soldiers further back and the one in front, each once for every group of lamps (`Room0..3.jpg`, `RoomPair.jpg`, `RoomLeader.jpg`, held as x / (1 + x); `RoomMask.png` says where the people are). The shader adds them up, so each lamp is struck, flickers and hums by itself; moves the layers past each other by how far away they are, for the mouse and for the film's camera; and adds the lamps' beams, dust, breath, and the title's shadow on the wall. The room keeps a bare stretch of wall for the title (`TITLE`, in 1920 x 1080 units) and is shifted so that it is behind the title on a screen of any shape. On another page the camera steps aside and the lights go down. Its pictures are let go when a match starts. A computer that cannot draw it gets a still of it (`MenuBackdrop.jpg`) |
| `MusicSynth`, `MusicPlayer` | The menu piece, rendered on the audio thread as it plays (`OnAudioFilterRead`), fading in and out; stingers on their own source |
| Volumes | Master through the listener; effects, music and interface multiplied in as each sound starts (`SoundBank.Volume`) |

## Effects and the picture

Effects are drawn with one small shader of the game's own (`Resources/Shaders/RecoilEffect.shader`: unlit, vertex colour, additive or see-through) and textures painted in code (`EffectResources`). Particle colours are eight-bit, so the additive material carries a brightness above white that lets fire and sparks catch the bloom.

| Piece | Job |
| --- | --- |
| `FxParticles` | One particle system per kind (sparks, dust, smoke, fire, energy), told where to put particles with `Emit`; one system serves every effect of its kind at once |
| `FxQuads`, `FxLights` | Pools of flat squares (scorch marks, shock rings) and point lights (flashes), lent out in turn |
| `WeaponFx` | Muzzle flashes (a mesh of crossed flames and a star), bullets in flight (a solid bright round with a streak, drawn flying at 360 m/s from the muzzle to where the shot ended; the sparks and the hole appear when it arrives; only the picture travels, the hit was settled when the trigger was pulled), impacts, what flies off each surface and off people, the body coming apart on a kill, the arrival shimmer, projectile trails, explosions. Raises `Exploded` for the camera shake |
| `SurfaceDecals`, `Decals`, `LevelSurfaces.Strike` | Bullet holes. The mark is cut out of the block's own triangles where the shot met it, so it follows boards, ribs and edges, and its picture (colour, normal, metal and smoothness, from `Resources/Decals`) is chosen by the surface. One mesh a kind, the oldest mark making way |
| `Wounds` | The same on people: up to sixteen a person, cut from the soldier, armor and kit at the bone that was hit and skinned to it: torn cloth, a starred plate, a graze on skin, and no blood. Gone when they come back |
| `FxBlasts` | Explosions, played from the 64 frames of `Resources/Effects/Explosion.png` (fire and smoke simulated by `art/effects/build_explosion.py`) by `Resources/Shaders/Explosion.shader` |
| `ScreenEffects` | A global post-processing volume made in code: bloom, tonemapping, colour, vignette, colour fringing; red edges when hurt or low, grey when out |
| `AutoGraphics`, `GraphicsTuner` | Quality on Auto: a first guess from the graphics card and screen, then one step down after two slow five-second windows, one step up between matches when there was time to spare; undone when stepping down does not help |
| `GraphicsSetup` | Video settings into the engine: quality presets on the pipeline asset (put back as they were when play stops in the Editor), ambient occlusion or ray traced light, camera anti-aliasing, frame cap, VSync, window mode |
| `RangeEnvironment` | The sky, the sun, the light from the sky, what shiny things reflect, and the haze in the distance |
| `FirstPersonCamera` | Explosion shake and the flinch when hit; only the picture moves, never the aim |

When the server applies damage to a person it sends them a `HurtMessage`: how much, the zone, and where it came from (back along the shot, or an explosion's centre). The HUD turns it into an arc round the crosshair that keeps pointing at the source as you turn.

### Levels

A map is still a list of boxes (`ArenaLayout`), which is what movement and bullets collide with on the server and on every computer. How a box looks is worked out from it on the client:

| Piece | Job |
| --- | --- |
| `LevelLook` | Decides, per map, what each box is: a crate, a pair of chests, a stack, a shipping container, a steel cabinet, a barrier, a panelled wall, a deck or a plain block, and what it is made of |
| `BlockMesh` | Builds the shape: planks and frames, corrugated sides between posts, pillars and coping, softened edges. Never outside the box, so what you see is what stops a bullet |
| `PropMesh` | The pieces crates, chests, cabinets and barriers are put together from: boards, battens, corners, hinges, hasps, nails |
| `LevelSurfaces` | Photographed surfaces (`Resources/Surfaces`; colour, normal map, metal, occlusion and smoothness), painted per block and laid at their real size in metres |

The surfaces and the sky are CC0, from Poly Haven; `art/surfaces/README.md` has the sources; `build_surfaces.py`, `build_props.py` (wood and painted steel for crates and containers) and `build_decals.py` (holes, wounds, stencils) make the files. The sun stands where the photographed sky has it.

### Ray tracing

**Built in, but switched off** until it has been run in Unity on a computer with a ray tracing card: it compiles only with the scripting define `RECOIL_RAYTRACING`, and `Rendering/RayTracing~/README.md` says how to switch it on. Without it, shadows are shadow maps and corners are darkened by URP's screen-space ambient occlusion, which the Project Doctor adds to the renderer.

With it, on Direct3D 12 and a card with DirectX Raytracing 1.1, `RayTracedLighting` (a renderer feature) runs a compute shader before anything solid is drawn. From every pixel it sends a few rays towards the sun, spread over its disc so that shadows soften with distance, and a few into the sky, to find how much of it walls and roofs hide. Sixteen neighbouring pixels use sixteen different patterns that a small filter then averages. The results go into URP's own screen-space shadow and ambient occlusion textures, so every material takes them with no shader of its own. The Video tab then has a **Ray tracing** switch, and the quality preset sets the number of rays. It is only ever a picture: nothing about hits or movement depends on it.

## Cosmetics

A player's look is a `CharacterLook`: the id of the item chosen for each slot (uniform colour, gear colour, pattern, headgear, skin tone, back) and their weapon skins (one for every weapon, plus any weapon with its own). The items are defined in code in `CosmeticCatalog` (`Shared/Cosmetics`), so the server can check a look without loading any content, and `LookRules.Sanitize` turns anything unknown into a default.

| Piece | Where | Job |
| --- | --- | --- |
| Catalog and rules | `CosmeticCatalog`, `CharacterLook`, `LookRules` (Shared) | What exists, what a legal look is, field looks for bots and practice targets (`LookRules.Field`: field colours and real camouflage only), anything-goes looks for the Customize dice (`LookRules.Random`) |
| Saved look | `CosmeticsLibrary` (Client/Cosmetics) | `cosmetics.json` beside the loadouts; raises `Changed` |
| On the wire | `NetMessages.WriteLook`/`ReadLook` | Each slot as its item's position in the catalog (one byte), then the per-weapon skins; at most about a kilobyte. Sent in the hello, in every `PlayerInfo`, and in a `Look` message when it changes |
| Drawing a character | `SoldierView`, `CharacterLookView`, `LookMaterials` (Client/Visuals) | The Blender-made skinned soldier in the uniform, gear and skin colours; headgear and back items on the head and torso bones; patterns drawn into small textures in code |
| Weapon skins | `ViewModelBuilder` (first person and others' hands), `RemotePlayerView` | The skin's materials in place of the weapon's own colours |
| The screen | `CustomizeScreen` (Client/UI), `CharacterPreview` | Categories, item tiles, and a character on a stage far below the level filmed into a render texture |

Catalog lists are append-only, because the wire format sends positions: add new items at the end and retire old ones by hiding them. The server passes a player's new look on at most twice a second, always ending on the latest.

Nothing cosmetic has a collider. The hitboxes are the same six parts for everyone, so what a player wears cannot make them harder to hit; team-coloured armbands are on every outfit so sides stay readable.

Colours for the uniform, the gear and the skin can be any colour at all: a mixed colour's id is the colour itself ("#RRGGBB"), and on the network it is the index 255 followed by its three bytes. `LookRules.Sanitize` keeps a well-formed mixed colour and turns anything else unknown into the default.

## Progression and ranked

Only matchmade matches count, because only a matchmade server's word is trusted: it was given the match by the backend, it checked every player's ticket, and it ran the match itself.

```mermaid
sequenceDiagram
    participant B as Backend
    participant S as Game server
    participant G as Game
    B-->>S: assignment: match id, playlist, ranked, players (side, level, weapon levels)
    G->>S: join with a ticket for that match
    Note over S: holds loadouts to the players' unlocks,<br/>puts them on the given sides, plays one match
    S->>B: report: per player kills, deaths, headshots, objective,<br/>rounds won, kills per weapon, outcome, stayed or left
    Note over B: XP, weapon XP, challenges, rating, history (once per match)
    S-->>G: match over: back to the menu
    G->>B: progression (shows what the match earned)
```

| Piece | Where | Job |
| --- | --- | --- |
| The numbers | `Shared/Progression/Progression.cs` | Level and weapon level curves, match XP, rank tiers and the Elo change; the report and assignment formats. Compiled into the backend too |
| Unlocks | `UnlockRules`, `PlayerUnlocks` (Shared/Loadouts) | What a player may carry; swaps anything locked for the starter. Used by the server in matchmade matches and by the loadout screen for its badges |
| Match stats | `ServerPlayer`, `GameMode.OnKill`, `ZoneMode`, `RoundMode` | Kills, headshots, kills per weapon, objective points, rounds won |
| The report | `GameServer.MatchFinished`, `FleetAgent` | Built when the match is decided, with anyone who left as a loss; posted to the backend with retries |
| One match per session | `GameMode` (match end), `GameServer.EndSession` | Sends everyone home with a "match over" reason; the server is then free for matchmaking |
| Awarding | backend `ProgressionService` | XP, weapon XP, challenges, ratings and history in one transaction; a second report of the same match changes nothing |
| Challenges | backend `Challenges` | Pools of daily and weekly challenges; each player's three per period are picked from a hash of their id and the date |
| Ranked matching | backend `MatchmakingService.MatchRankedAsync` | Oldest first, the closest-rated others within a window that widens with waiting; full matches only; snake-draft teams |
| In the game | `ProgressionCache`, `ProgressScreen`, `DuelUi` profile and Ranked box, `LoadoutPanel` badges | Shows what the backend says |

Ratings are Elo against the other side's average, with a larger step during the five placement matches and a smaller one after thirty. A ranked no-show (sent by the matchmaker but never reported) loses.

## Accounts and the backend

> **Switched off in the game for now.** `GameServices.AccountsEnabled` is false: the menu has no sign-in, no request goes to the backend, and loadouts and settings stay on the computer. Everything below still exists and is tested; setting the flag to true brings it back. The plan is to make accounts required when they return.

```mermaid
flowchart LR
    Game[Game client] -- "HTTPS, JSON<br/>access token" --> API[ASP.NET Core API]
    API --> PG[(PostgreSQL<br/>accounts, profiles,<br/>loadouts, settings)]
    API --> Redis[(Redis<br/>sessions, codes,<br/>failed sign-ins)]
    API -- email --> Mail[Mail provider]
    Game -- "join ticket" --> GS[Game server]
    GS -. "checks the signature<br/>with a shared key,<br/>no call to the API" .-> GS
    Game -- "UDP gameplay" --> GS
```

The backend's [README](../backend/README.md) lists every route, setting and safeguard. In outline:

- **Accounts.** Sign-up with email, username and password. Signing in takes either the email or the username. A six-digit code and a link are emailed to verify the address. Forgotten passwords are reset with an emailed code; changing or resetting a password signs every other device out at once.
- **Passwords** are stored only as Argon2id hashes, with the cost recorded in each hash so it can be raised later without breaking anyone's sign-in.
- **Sessions.** A 15-minute access token, and a 30-day refresh token that works once and is replaced on every use. A refresh token used twice means it was copied, and ends the session. The game shares one refresh between requests that need it at the same moment, so it never trips this itself.
- **Guessing.** Per-account lockout that doubles, codes that die after five wrong guesses, per-address request limits, and the same answer (in about the same time) for a wrong password as for an account that does not exist.
- **Player data.** A profile (level, XP, currency, rating: all at their starting values until progression and ranked arrive), loadouts and settings. Settings follow the same newest-wins rule as loadouts.
- **Join tickets.** A signed note from the backend saying "this connection is this account". A game server given the same key checks it by itself and uses the account's name; without a valid ticket it turns the player away with a reason. A ticket for ranked play is only issued to an account with a verified email, and a server started with `-ranked` admits no other kind. That is how "verify your email before ranked" is enforced end to end. Servers without the key (a match hosted from the menu) still admit anyone.

### In the game

`AccountClient` is the game's side of all of this, with no Unity in it beyond JSON, so the tests run it against the real API. `GameServices` owns it, the loadout library and their sync for as long as the game runs, whichever scene is open. Sign-ins are kept per profile: the Editor has its own, so the Editor and a build on the same computer can be two different players.

The refresh token is kept in a file in the user's application data folder, as a browser keeps its cookies. Anyone who copies that file can be that player until the session is ended.

### Shared with the game

| File | In the game | In the backend |
| --- | --- | --- |
| `Shared/Loadouts/LoadoutData.cs` | The save format | The format of `/v1/loadouts` |
| `Shared/Loadouts/LoadoutSync.cs` | Merging what comes back | Merging what arrives |
| `Shared/Net/GameTicket.cs` | Game servers check tickets | The API writes them |

These files may use nothing but `System`, so they compile in both.

### How it is tested

- The backend's own tests (61) start the whole API in memory against a real PostgreSQL and Redis, each class in a fresh database built by the migrations: sign-up rules, races for one username, lockout timings, refresh-token reuse, tokens cut off after a password reset, codes that stop working, loadout merges between two devices, settings, tickets, rate limits, and requests that are malformed or too large.
- The game's tests run the game's own `AccountClient` and `LoadoutAccountSync` against the real API as a separate process, then take the ticket it issues to a real `GameServer`: sign up, verify by the emailed code, stay signed in across a restart, share one token refresh between five requests, be signed out when the password is reset elsewhere, carry loadouts (and a deletion) from one computer to another, and join a match under the account's name.

### Still to come

- **Matchmaking** (Phase 6): queues in Redis, a matchmaker that groups players by rating and ping, and game servers allocated on demand, which will issue tickets bound to a specific server.
- **Results** (Phases 6 and 7): game servers report match outcomes to the API with their own credential, and the API awards XP and updates stats. Clients never report results.
- **Social** (Phase 10): friends, parties, invites, block and report.

## Project conventions

- Data that designers tune lives in ScriptableObject assets under `Content/`, never as constants in code.
- Physics layers are referenced by index through `GameLayers`: `Character` (8) for movement capsules, `Hitbox` (9) for per-body-part damage colliders, and `ServerCharacter` (10) and `ServerHitbox` (11) for the server's copies. Bullets hit the world and hitboxes; movement collides with the world.
- Units are metres, seconds and degrees.
- Levels and props are built from code (`RangeLayout`, `ArenaLayout`, and `LevelLook` for how they look; see "Levels" above). Characters and weapons use Blender-made models (see "Models" below).

### When something fails

`ErrorReport` (Client/Diagnostics) listens to Unity's log from the moment a scene loads and writes the first 40 different errors of the session, each with its stack, to `Logs/Recoil-errors.txt` (in the project folder in the Editor, the persistent data folder in a build), so an error that repeats every frame cannot bury the one that caused it. In the Editor and in development builds a note in the corner of the screen gives the count, the first error and the file's path. The parts that are only pictures (a soldier's model, the weapon effects, first-person arms) are built inside guards: if one fails, it reports once and the game carries on without it, rather than throwing every frame from an object left half made.

### Models

`art/blender/recoil_models.py` builds the game's models in Blender from code and exports them to `Resources/Models/*.bytes`, a small format `ModelFile` reads (positions, normals, UVs and one submesh per material zone):

    blender -b --python art/blender/recoil_models.py -- --out game/Assets/_Project/Resources/Models --preview <folder>
    blender -b --python art/blender/recoil_models.py -- --out game/Assets/_Project/Resources/Models --weapons

(`--weapons` rebuilds only the blades and the projectiles, in a few seconds.) The guns have a script of their own, which makes each gun's meshes and the four pictures it is painted with (all of them take most of an hour; name some to make only those):

    blender -b --python art/blender/make_guns.py -- [--shapes] [--out <folder>] [ar_m4a1 ...]

- **The soldier** is a realistic human soldier. The body and face start from the MakeHuman base mesh and data (CC0, vendored in `art/makehuman`): `art/blender/human.py` shapes it with MakeHuman's macro targets (a young adult man, athletic, a little taller than average), stands it in the rest pose (feet under the hips, arms hanging a little away from the body, fingers loosely curled), folds MakeHuman's skin weights onto the game's fifteen bones, and builds the head: smoothed once, with MakeHuman's eye model fitted to it. `art/blender/face.py` gives it a face, mixing in MakeHuman's detail targets (a brow ridge, cheekbones, a narrower nose, a firm jaw; the skull above the brow and the neck stay put, so helmets and collars fit), closes the lips, lays the head out in its texture with the whole face in one piece, grows the eyelashes hair by hair along the lids, and bakes what the painter needs: where on the head each texel is, how enclosed it is, and where hair grows. `art/blender/paint_face.py` then paints the skin (`SkinAlbedo.png`, `SkinNormal.jpg`) and the eyes (`EyeAlbedo.png`) with numpy: every hair of the brows and the stubble, lids, lips, freckles, the warmer and cooler parts of a face, pores and the lines it makes, in neutral grey so any skin tone can colour it. To change the face, edit `face.py`'s `SHAPE` or the painter and run the export with `--faces`: it rebuilds only the head, the hair, the beanie and the bandana, and leaves every other mesh as it was, byte for byte. `art/blender/outfit.py` dresses it: the shirt, trousers, collar, cuffs, gloves, armbands, pocket flaps, elbow and knee pads are cut from the body's own surface along smooth hems, lifted off it, eased smooth like cloth, given folds (bunched at the elbows and cuffs, bloused over the boots, creased at the knees) and layered each on the one beneath; the boots are lofted through slices of the foot with soles and laces; the plate carrier (curved front and back plate bags with shooter's cuts, webbing, cummerbund, padded shoulder straps, magazine, admin, radio and medical pouches, a name tape, a drag handle) and the belt kit are fitted to the torso. It is exported as three skinned meshes on one fifteen-bone skeleton (`Soldier.bytes`, format RCM2): `Body` (head, eyes, lashes), `Uniform` and `Kit`; each vertex follows up to two bones. The skeleton's joints are the body's own (hips, knees, ankles, shoulders, elbows, wrists). `SoldierView` builds the skeleton from the file, draws each skinned mesh with a `SkinnedMeshRenderer`, and poses the bones every frame: legs walk and run with the speed, step sideways when strafing, bend to crouch, tuck in the air and stretch out in a slide; torso, head and gun share the view's pitch; each arm is solved (two-bone IK) to the gun's grip and handguard. Zones take the uniform's colour and pattern, the gear's colour, the skin tone (the face's texture tinted by `ModelMaterials.SkinTint`), the eye texture (`EyeAlbedo.png`), and the team's colour on the armbands and the admin pouch's patch.
- **Texture maps** (`art/blender/textures.py`): the uniform and the kit each have one UV layout shared by all their pieces, and two maps baked over it in Blender: a normal map (`UniformNormal.jpg`, `KitNormal.jpg`) with the cloth's weave, a ripstop grid, stitching along every hem and seam, leather grain on the boots, neoprene on the gloves, nylon on the carrier and pouches, twill on the webbing, all from CC0 Poly Haven height maps at their real size (`art/polyhaven`), and a shade map (`UniformShade.jpg`, `KitShade.jpg`) of ambient occlusion in folds and under straps, pouches and pads. The face's own maps are painted (above), its skin shaded where the eyes, ears and jaw enclose it. After the bakes, `fill_margins.py` (run by the export in the system's Python, with numpy) fills the empty space round each map's UV islands with the nearest island's colour, so the smaller mipmaps seen at a distance never blend the black background into faces and clothes. In the game every model material is lit through a normal map (`ModelMaterials.Lit`); `ModelMaterials.ApplyMaps` lays a mesh's maps over its renderer with a property block, so the materials stay shared. The uniform's pattern is a detail layer (URP Lit's `_DETAIL_MULX2`) over the shade map, sized from each mesh's texel scale so it is two repeats a metre on every mesh. `Resources/Materials/SoldierLit` and `SoldierPattern` exist so a built game keeps those shader variants.
- **Hairstyles** (`art/blender/hair.py`, the `Hair` cosmetic slot): crew cut, buzz cut, shaved, side part, slicked back, mohawk, curly top and bun. Each is a shell over the scalp: where hair grows, how thick it lies and which way it is combed, cut cleanly at the hairline and thickening in from it, ridged into clumps along the comb direction, with its strands in a normal map (`Hair<Style>Normal.jpg`: noise smeared through the texture along the way the hair is combed, so the strands follow it wherever it turns). Shaved is the scalp's own stubble, painted in the skin texture. The hairstyle shows bare-headed and under a headset or bandana; helmets and hats cover it.
- **Headgear and back items** (`Gear.bytes`): the hairstyles, then combat helmet, cap, beanie, headset, boonie hat, helmet headset, bandana; assault pack, hydration pack, radio pack, rucksack, pack with bedroll, scarf. They are modelled round a reference head and back and fitted to the realistic head and plate carrier when exported; the beanie and bandana lie on the skin, so they are cut to the head itself (`close_headgear`). `CharacterLookView` hangs the chosen ones on the head and torso bones.
- **Winding.** The model files keep Blender's triangle order: counter-clockwise round each face's outward normal. Unity draws a triangle only when its corners run clockwise seen from the front, so `ModelFile.ParseSet` turns every triangle round as it reads it. Drawn as stored, every model showed its inside (hollow faces, helmets seen into, hands that looked cut open), which no Blender preview showed, because Blender draws both sides. `ModelTests.EveryModel_FacesOutward_AsUnityDrawsIt` checks every model in every file.
- **Guns** (`Resources/Models/Weapons`) are real weapons, twenty of them, each modelled whole at its real size in its own frame (+z to the muzzle, the origin on the bore above the trigger). `art/blender/gunsmith.py` has the shapes (solids cut from and joined to one another, `Carve`, with every sharp edge rounded off; it reports any mesh that comes out folded or open), `firearms.py` (the M4A1, AK-47, MP5, P90, and the parts guns share), `firearms_more.py` and `sidearms.py` the guns, and `gun_finish.py` what they are made of: some thirty finishes (blued steel, parkerised, anodised, bare steel, brass, walnut, stippled polymer...), each with its grain and the way it wears, and the makers' marks cut into the sides (made up, as the makers are). Each gun has a texture layout of its own (`unwrap` and `pack`: every face laid flat with the barrel along u, so a pattern runs one way over the whole gun) and four pictures baked over it: `<id>Albedo.jpg`, `<id>Normal.jpg`, `<id>Mask.png` (metallic, occlusion and smoothness, as URP Lit wants them) and `<id>Shade.jpg` (only the shade, wear and dirt, in grey, for a skin to colour).
  - *The file*, `<id>.bytes`, is format RCM4: RCM3 with each vertex in 16 bytes instead of 32 (see `make_guns.write`). A gun is its body and pieces the game can swap or move, `<id>.<Piece>`: `Mag` (lengthened about the magazine well for an extended magazine, swapped for a drum, dropped out during a reload; the RPG-7's is its loaded grenade), `Stock`, `Irons` (iron sights, carry handle, built-in scope, put away under an optic), `Mount` (a side or claw mount, shown under an optic), and the parts that move: `Slide`, `Bolt`, `Charge`, `Pump`, `Cylinder`, `Crane`, `Barrels`, `Cover`...
  - *Parts say how they move* in named points of their own: `Travel` (how far it slides, and the line it turns about), `Pivot` (where that line is, and how many degrees) and `On <Part>` (what it rides on). `PartMotion` reads them, and `GunAction` works them as the gun fires: a slide or bolt thrown back and home, locked back on an empty magazine, a pump worked after the shot, a cylinder turned a chamber on.
  - *Points on the body* (`ModelPoint`): Muzzle, Eye (where the eye goes to aim through its sights), Rail, Under, Side, Grip, Trigger, Support or Foregrip, Mag and Butt. `ViewModelBuilder.BuildWhole` hangs the pieces, fits attachments at the points (optics on the Rail set the eye line, muzzle devices on the Muzzle, foregrips Under, lasers at the Side), and lays the weapon out: aimed, the Eye is at the camera; at the hip, it is low and to the right and canted 10 degrees.
  - *Colour.* `GunMaterials.For` makes a gun's materials, from `Resources/Materials/GunLit`, `GunSkin` and `GunPattern` (which exist so a built game keeps those shader variants). Without a skin a gun is drawn in its own pictures. With one, its main finish (zone primary) takes the skin's colour and pattern over the Shade picture, and its grips and controls (zone dark) the skin's dark colour, with the relief, the wear and the marks still there; bare steel, brass and glass (zone metal) stay as they are. `ViewModelBuilder.Preload` reads a loadout's guns as soon as it is chosen, so none is read from the disk in the middle of a fight.
- **Blades** (`art/blender/blades.py`, in `Guns.bytes`, format RCM3): the ten melee weapons, a mesh each, with Grip and Muzzle points and the same zones. Their UVs are box-projected over the real surfaces at six repeats a metre, so a pattern is the same size everywhere. A weapon without a model is still put together from the `GunParts` pieces, stretched to its proportions.
- **Sights.** Each handgun is modelled with sights made to be seen (`clear_sights` in sidearms.py): a rear notch between two blocks, a front post with light either side of it, and points (`Rear Sight`, `Front Sight`) on whichever part carries them, the slide or the frame. `HandgunSights` (Client/Weapons) lays three glowing dots on their faces, and they move with the slide. The eye line runs through the three dots. Aimed, a handgun is held 7 cm further out than its Eye point, so it covers less of the target. The dots' colours come from Settings, Sights, and the weapon is rebuilt when they change. A full scope (`ReticleStyle.Scope`: the snipers and the 6x and 10x optics) is drawn by the HUD in layers: a black housing round the lens's soft dark rim (`ScopePainter.PaintLens`), bigger than the screen so it can close in as the weapon comes up and sway as the view turns and the player walks; the reticle (`ScopePainter.PaintReticle`, in the style and colours chosen), fixed at the screen's centre, where the shots go; and under it the zoom and the range. The weapon model is taken away once the scope covers the screen enough (`LocalPlayerController.ScopeHidesWeapon`). How far a scope zooms is scaled by the player's choice (`LocalPlayerController.AimZoom`), for the camera and the aim sensitivity alike; it only changes what this player sees. The settings (`GameSettings.Reticle`, `ScopeLines`, `Glow`, `PistolDots`, `ScopeZoom`, `ScopeSway`) are on this machine only, chosen in the Settings screen's Sights tab, which previews them with the same painter.
- **Hands** are one jointed glove (`art/blender/glove.py`, exported as `HandR.bytes` and `HandL.bytes`, with the pictures `HandsNormal.jpg` and `HandsShade.jpg`): stitched leather panels, knuckle guards and a wrist strap on seventeen bones (the wrist, the forearm that turns the cuff, and three to a finger). The player's own hands and every soldier's are the same model.
  - *How it holds things* is worked out, not posed by hand. `art/blender/grips.py` closes the glove on a gun's real surface: it moves the wrist and bends the fingers until the palm and every fingertip lie on it without going into it (to about a millimetre), the finger on the trigger, the wrist no more bent than a wrist goes. `art/blender/holds.py` says what each weapon needs held (Grip, Ready with the finger off the trigger, Support, and for reloading Mag, Bolt, Slide, Charge, Cover, Round...; `Support+Vertical` or `Mag+Drum` when such a thing is fitted), solves them all (`-- 0 1 out.pkl [weapon ...]`; the guns take about twenty minutes, so share them out: the first two numbers are which part of how many) and packs them (`-- --pack a.pkl b.pkl ...`) into `Handling.bytes`, which `HandHolds` reads. A gun whose shape changes has to have its holds solved again.
  - *Reloads* (`Client/Weapons/Reloads.cs`) are a script for each gun, the way the real one is loaded: where each hand is when, what the parts do, how the gun is tipped to get at them, and what is heard. The AK's magazine rocks in on its front lug, the P90's is drawn out from under its sight, the M870 and the M24 take a round at a time, the revolver's cases are knocked out with the muzzle up, the PKM has its cover lifted and its belt laid in. A `HandlingMotion` is plain keys over time; `GunHandling` plays it by the simulation's own clock (so the magazine is in when the rounds are, whatever the reload time), carries the parts with the hand that has them, and says what is heard (`HandlingCue`). Neither uses Unity objects, so `HandlingTests` plays every reload of every gun from the real files and checks that no hand jumps, every part comes home and each sound comes once and in order.
  - *Drawing them*: `HandRig` puts a glove on its seventeen bones and turns the cuff up the arm. `FirstPersonArms` lays a sleeved upper arm and forearm from a shoulder beside the camera to each wrist every frame, the elbow swung to where the hand's own forearm would lie but never lifted into view. The sleeves are made in code (`SleeveShape`): closed, rounded tubes with a rolled cuff, in the uniform's material with its pattern at the soldier's scale.
  - *Other players* do the same: a snapshot carries whether a player is reloading and whether from empty (`SnapshotPlayer.Reloading`, `ReloadingEmpty`), and `HeldGun` works the gun in the soldier's hands from that, with their shots cycling its slide or bolt, and lets nearby players hear it.
  - *Looking a weapon over* (`Client/Weapons/Inspections.cs`, F) is a script of the same kind for each gun and blade, `GunRoutine.Look`. It is only for show, so it is not in a command: the server never hears of it, and firing, aiming, sprinting, loading or swapping stops it and eases the parts back.
  - *The trigger* is a part like any other (`art/blender/split_triggers.py` takes it out of the body), pulled by `GunAction.Pull`, with the first finger's two end joints following it.
- **The gun in front of everything** (`Client/Weapons/NearView.cs`). What you hold is posed at its true size and then shrunk to 0.15 about the eye, which leaves the picture exactly as it was but puts all of it nearer than a wall or your own chest can be. Whatever leaves the gun for the world (tracers, smoke, light, a thrown grenade) starts at its true place, `WeaponViewModel.MuzzlePoint`, this side of any wall in the way. It takes no shadows, which come from a body standing slightly elsewhere; a few rays towards the sun darken all of it together in the shade.
- **Your own body** (`LocalBodyView`, made with the local player in `PlayerRigFactory`): two copies of the soldier in the player's look, posed from the drawn position and the view each frame. The one you see has its head and arms folded to nothing (the camera is where the head would be, and the first-person arms are on the weapon), casts no shadow, stays upright, and stands a little behind the eye, further the more you look down. Crouched, it crouches as deep as the eye goes (its hips drop the whole of the eye's drop, as far as the legs bend, where everyone else's drop `SoldierView.CrouchShare` of it), and every frame, whatever the pose, `KeepClear` moves it back until the camera, where it really is (a hard landing dips it up to 30 cm below the eye), is at least 8 cm in front of the chest and vest and of the belt and hips, or clear above them. The chest's shape comes from the model as it loads (`BodyProfile`: the front-most point of what each bone moves, in 2 cm bands), so no pose, crouch or slide can leave the camera inside the armour. The other is the whole soldier holding your weapon, drawn only as a shadow. Neither has a collider.
- **The menu's room** (`art/menu/build_room.py`) is built from the same models. `props FOLDER` fetches the crates, tins, lamps and shelves (Poly Haven, CC0); `render FOLDER OUT` renders the three layers under the four groups of lamps (about an hour); `pack OUT DENOISER` cleans them with Intel's Open Image Denoise and writes the game's pictures and `MenuRoomParts.hlsl`, where everything is in them.

The script also renders previews (the soldier front and back, a close-up of the face, every headgear and pack, assembled guns, and soldiers posed by the game's own rig rules and skinned the way Unity skins them), which is how the models were checked. Without the model files the game falls back to the simple shapes. Hitboxes are unchanged and separate: no pose or outfit makes anyone easier or harder to hit.
