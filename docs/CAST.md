# Casting: someone shows their own screen on the TV

A service on the device (Moonlight, an AirPlay receiver such as UxPlay, or any other program that draws a
fullscreen window) can take the screen for a while: someone in the room shows their own computer on the TV. CARACAL
pauses the playlist under it and goes on by itself when the cast ends, also when the casting computer simply
disappears (lid closed, network down).

CARACAL does not stream anything itself. It only gives the screen away and takes it back. The casting service
(for example *caracal-cast*) finds the people who want to cast, starts the receiver and holds the screen with a
lease.

## What happens on the device

| | During a cast | After it |
|---|---|---|
| Playlist | paused, commands from the admin UI and Fleet wait | the item that was on the screen is loaded again, its time goes on |
| Page | stays loaded under the cast; videos and cameras stop, so the video decoder is free | |
| Countdown bar | hidden | back |
| Notifications | only `critical` ones come on the screen, the others wait in the queue (or expire); the setting *During a cast show* (`cast`: `critical`, `none`, `all`) changes it | the queue goes on |
| Screen switched off | comes on for the time of the cast | off again |
| Black screen watch | never restarts the player | as before |
| Emergency message (Fleet takeover) | ends the cast; new casts are refused while it is on | |

The admin UI shows *Casting: name* on the overview with a button that ends the cast. CARACAL Fleet sees the cast
in the snapshot (`cast`) and can end it with `DELETE /api/fleet/v1/player/cast`.

## The API for the casting service

Only for processes of the device: from `127.0.0.1` with the header `X-Caracal-Local` and the key from
`/var/lib/caracal/local.key` (the same as the player and the overlay use; in Docker mount `/var/lib/caracal`).

| Request | Body | Answer |
|---|---|---|
| `PUT /api/player/cast` | `{"who": "Michal", "source": "moonlight", "lease": 20}` | `200 {"session": "…", "until": …}` · `409` someone else casts (`detail.who`) or an emergency message is on |
| `PUT /api/player/cast` | `{"session": "…", "lease": 20}` | `200` renewed · `410` the cast was ended (admin UI, Fleet, emergency message, lease ran out): close the receiver |
| `DELETE /api/player/cast?session=…` | | `200 {"ended": true}`; `ended` is false when that cast had ended already (another one is left alone) |
| `GET /api/player/cast` | | `{"who", "source", "started", "until"}` or `{}` |

`lease` is in seconds, 5 to 120, 20 when missing. Renew it about every 5 seconds: with a lease of 20 s the
playlist comes back at most 20 s after the casting computer disappeared.

## Rules for the casting service

1. Ask for the screen **before** the receiver draws: `PUT` without a session. On `409` show nothing.
2. Make the receiver's window fullscreen and keep it above the player:
   `wmctrl -i -r <window> -b add,fullscreen,above`. The player does not raise its windows during a cast, and the
   cells of a multi view and the zones of a screen layout go below.
3. Renew with the session every ~5 s. On `410` close the receiver at once.
4. When the receiver ends (the person stopped casting, the connection dropped), close it and `DELETE` with the
   session.
5. If the service itself dies, the lease runs out and CARACAL takes the screen back.

## A minimal example

```bash
KEY=$(cat /var/lib/caracal/local.key)
api() { curl -fsS -H "X-Caracal-Local: $KEY" -H 'Content-Type: application/json' "$@"; }

SESSION=$(api -X PUT http://127.0.0.1:8080/api/player/cast \
  -d '{"who":"Michal","source":"moonlight"}' | jq -r .session) || exit 1
moonlight stream my-pc Desktop &
RECEIVER=$!
while kill -0 $RECEIVER 2>/dev/null; do
  api -X PUT http://127.0.0.1:8080/api/player/cast -d "{\"session\":\"$SESSION\"}" >/dev/null || kill $RECEIVER
  sleep 5
done
api -X DELETE "http://127.0.0.1:8080/api/player/cast?session=$SESSION" >/dev/null
```
