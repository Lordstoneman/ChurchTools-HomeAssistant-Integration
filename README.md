# ChurchTools für Home Assistant

## Installation
1. Ordner `custom_components/churchtools` nach `<config>/custom_components/` kopieren.
2. Home Assistant neu starten.
3. Einstellungen → Geräte & Dienste → Integration hinzufügen → **ChurchTools**.
4. URL (z. B. `gemeinde.church.tools`) und Login-Token eingeben.
   Token: in ChurchTools unter *Person → Berechtigungen → Login-Token*.

## Entities
| Entity | Zweck |
|---|---|
| `calendar.churchtools_veranstaltungen` | alle Events (inkl. Dienst-Team in der Beschreibung) |
| `calendar.churchtools_meine_dienste` | nur Events, bei denen du eingeteilt bist |
| `sensor.churchtools_nachster_dienst` | State = Startzeit, Attribute: `event_name`, `my_services`, `team` |
| `sensor.churchtools_nachstes_event` | dito für das nächste Event allgemein |
| `binary_sensor.churchtools_dienst_heute` | `on`, wenn du heute einen Dienst hast |

(Entity-IDs können je nach HA-Version leicht abweichen, z. B. `nachster` vs. `naechster`.)

## Automationen
```yaml
# 1 Tag vorher erinnern (Kalender-Trigger)
trigger:
  - platform: calendar
    event: start
    offset: "-24:00:00"
    entity_id: calendar.churchtools_meine_dienste
action:
  - service: notify.mobile_app_dein_handy
    data:
      title: "Dienst morgen"
      message: "{{ trigger.calendar_event.summary }}"

# Alternativ per Sensor: 2 Stunden vor Beginn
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
