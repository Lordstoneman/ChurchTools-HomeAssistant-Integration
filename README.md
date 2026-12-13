# ChurchTools für Home Assistant

## Installation
1. Copy folder `churchtools` to `<config>/custom_components/`.
2. Restart Home Assistant.
3. Settings → Devices & services → Add Integration → **ChurchTools**.
4. Input URL (`<church>.church.tools`) and Login-Token.
   Token: in ChurchTools under *My Profile → Login-Token*.

## Entities
| Entity | Purpose |
|---|---|
| `calendar.churchtools_veranstaltungen` | all events (incl. Service-Team in the Description) |
| `calendar.churchtools_meine_dienste` | only events you're serving in |
| `sensor.churchtools_nachster_dienst` | State = starttime, Attribute: `event_name`, `my_services`, `team` |
| `sensor.churchtools_nachstes_event` | Same goes for the next event in general  |
| `binary_sensor.churchtools_dienst_heute` | `on`, if you've got a service today |

(Entity-IDs could change depending on your HA version, ex. `nachster` vs. `naechster`.)

## Automations
```yaml
# Remind 1 Day prior (Calender-Trigger)
trigger:
  - platform: calendar
    event: start
    offset: "-24:00:00"
    entity_id: calendar.churchtools_meine_dienste
action:
  - service: notify.mobile_app_your_phone
    data:
      title: "Service Tomorrow"
      message: "{{ trigger.calendar_event.summary }}"

# Alternatively per sensor: 2 hours prior to event start
trigger:
  - platform: time
    at: sensor.churchtools_nachster_dienst
    offset: "-02:00:00"
action:
  - service: notify.mobile_app_dein_handy
    data:
      message: >
        {{ state_attr('sensor.churchtools_nachster_dienst','event_name') }}:
        {{ state_attr('sensor.churchtools_nachster_dienst','my_services') | join(', ') }}
```
