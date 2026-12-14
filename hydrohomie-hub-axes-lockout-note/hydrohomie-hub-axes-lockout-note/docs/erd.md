```mermaid
erDiagram
    SensorNode ||--o{ SensorReading : "has readings"
    SensorNode ||--o| AlertThreshold : "has one"
    SensorNode ||--o{ Alert : "raises"
    SensorNode |o--o{ Resident : "zone (SET NULL)"
    SensorReading |o--o{ Alert : "triggered by (SET NULL)"
    Resident |o--o{ SMSLog : "received (SET NULL)"
    Alert |o--o{ SMSLog : "caused (SET NULL)"
    User |o--o{ Announcement : "created_by (SET NULL)"

    SensorNode { string node_id UK
                 string name
                 bool is_public
                 float sensor_height_cm }
    SensorReading { float distance_cm
                    bool float_triggered
                    datetime created_at }
    AlertThreshold { float alert_distance_cm
                     int cooldown_minutes }
    Alert { string status
            float distance_cm
            float threshold_cm }
    Resident { string full_name
               string phone_number UK
               string address
               bool receives_sms }
    SMSLog { string phone_number
             text body
             string status
             string provider_sid }
    Announcement { string title
                   text body
                   bool publish_to_public }
    KeywordResponse { string keyword UK
                      text response_text }
    PublishStatus { datetime last_success_at
                    text last_error }
```