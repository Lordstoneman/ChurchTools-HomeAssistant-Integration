# ChurchTools for Home Assistant

## Installation
1. Copy folder `churchtools` to `<config>/custom_components/`.
2. Restart Home Assistant.
3. Settings → Devices & services → Add Integration → **ChurchTools**.
4. Input URL (`<church>.church.tools`) and Login-Token.
   Token: in ChurchTools under *My Profile → Login-Token*.

## Entities
| Entity | Purpose |
|---|---|
| `calendar.churchtools_events` | all events (incl. Service-Team in the Description) |
| `calendar.churchtools_my_services` | only events you're serving in |
| `sensor.churchtools_next_service` | State = starttime, Attribute: `event_name`, `my_services`, `team` |
| `sensor.churchtools_next_event` | Same goes for the next event in general  |
| `binary_sensor.churchtools_service_today` | `on`, if you've got a service today |

(Entity-IDs could change depending on your HA version, ex. `nachster` vs. `naechster`.)

## Automations
```yaml
# Remind 1 Day prior (Calender-Trigger)
trigger:
  - platform: calendar
    event: start
    offset: "-24:00:00"
    entity_id: calendar.churchtools_my_services
action:
  - service: notify.mobile_app_your_phone
    data:
      title: "Service Tomorrow"
      message: "{{ trigger.calendar_event.summary }}"

# Alternatively per sensor: 2 hours prior to event start
trigger:
  - platform: time
    at: sensor.churchtools_next_service
    offset: "-02:00:00"
action:
  - service: notify.mobile_app_dein_handy
    data:
      message: >
        {{ state_attr('sensor.churchtools_next_service','event_name') }}:
        {{ state_attr('sensor.churchtools_next_service','my_services') | join(', ') }}
```

## Schedule

**Action `churchtools.get_agenda`** (Developer Tools → Actions) returns the schedule as a response:
```yaml
action: churchtools.get_agenda
data:
  scope: next_service   # or next_event; alternatively, event_id: 1234
response_variable: plan
```
Response: `plan.event` (id, name, start, end) and `plan.agenda` with `plan_text` and `items`
(for each item: `position`, `type`, `title`, `time`, `duration_minutes`, `responsible`, `note`, `song`).

**Sensors** `sensor.churchtools_agenda_next_service` / `..._next_event`:
State = Number of elements, attributes: `event_id`, `event_name`, `plan_text`, `items`, `final`.
