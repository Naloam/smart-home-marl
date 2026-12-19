// Node firmware for the low-voltage bench. No control policy runs on the node.
#include <Arduino.h>
#include <WiFi.h>
#include <Wire.h>
#include <ArduinoJson.h>
#include <Adafruit_SHT31.h>
#include <BH1750.h>
#include <Adafruit_INA219.h>
#include <mqtt_client.h>
#include <time.h>
#if __has_include("local.h")
#include "local.h"
#else
#define WIFI_NAME ""
#define WIFI_SECRET ""
#define BROKER_URI ""
#define ROOM "living_room"
#define TIME_SERVER "pool.ntp.org"
#endif

static const int LED_PIN=25, FAN_PIN=26, PIR_PIN=27;
static const char *room=ROOM, *device=ROOM "_node";
static const char *commandTopic="home/v1/" ROOM "/cmd";
static const char *stateTopic="home/v1/" ROOM "/state";
static const char *ackTopic="home/v1/" ROOM "/ack";
static const char *sensorTopic="home/v1/" ROOM "/telemetry";
static const char *heartTopic="home/v1/system/heartbeat";
static esp_mqtt_client_handle_t client=nullptr;
static Adafruit_SHT31 sht;
static BH1750 lux;
static Adafruit_INA219 meter;
static bool hasMeter=false;
static bool hasSht=false, hasLux=false, fan=false;
static volatile bool online=false;
static uint32_t sequenceId=0, lastCommand=0, lastReport=0, lastHeartbeat=0;
static int level=0;
static QueueHandle_t commands;
struct Packet { char data[768]; };
static String seen[32];
static uint8_t cursor=0;

static String timestamp(time_t t){
  tm parts;
  gmtime_r(&t,&parts);
  char out[24];
  strftime(out,sizeof(out),"%Y-%m-%dT%H:%M:%SZ",&parts);
  return String(out);
}

static void sendDoc(const char *topic, JsonDocument &doc,bool retain=false){
  doc["schema_version"]="1.0";
  doc["device_id"]=device;
  doc["room_id"]=room;
  doc["timestamp"]=timestamp(time(nullptr));
  doc["sequence"]=++sequenceId;
  String raw;
  serializeJson(doc,raw);
  esp_mqtt_client_publish(client,topic,raw.c_str(),raw.length(),1,retain);
}
static void outputs(int l,bool f){
  level=l;
  fan=f;
  ledcWrite(0,l*85);
  digitalWrite(FAN_PIN,f ? HIGH:LOW);
}
static void reportState(){
  JsonDocument state;
  state["light_level"]=level;
  state["fan_on"]=fan;
  sendDoc(stateTopic,state,true);
}
static void telemetry(){
  JsonDocument msg;
  float t=hasSht?sht.readTemperature():NAN;
  float h=hasSht?sht.readHumidity():NAN;
  float light=hasLux?lux.readLightLevel():-1;
  bool valid=isfinite(t)&&isfinite(h)&&light>=0;
  if(hasMeter){
    const float watts=meter.getPower_mW()/1000.0f;
    if(meter.success() && isfinite(watts) && watts>=0)
      msg["sensors"]["measured_power_w"]=watts;
  }
  msg["sensors"]["temperature_c"]=t;
  msg["sensors"]["relative_humidity_pct"]=h;
  if(light>=0) msg["sensors"]["illuminance_lux"]=light;
  else msg["sensors"]["illuminance_lux"]=nullptr;
  msg["sensors"]["occupancy"]=digitalRead(PIR_PIN)?"occupied":"unoccupied";
  msg["quality"]["valid"]=valid;
  msg["quality"]["stale"]=false;
  JsonArray errors=msg["quality"]["errors"].to<JsonArray>();
  if(!valid) errors.add("sensor_error");
  sendDoc(sensorTopic,msg);
}

static void handleCommand(Packet &packet){
  JsonDocument msg,ack;
  if(deserializeJson(msg,packet.data)||msg["schema_version"]!="1.0"||
      msg["room_id"]!=room||!msg["command_id"].is<const char*>()) return;
  String id=msg["command_id"].as<String>();
  if(id.length()!=36) return;
  time_t now=time(nullptr);
  String expiry=msg["expires_at"]|"",issued=msg["issued_at"]|"";
  JsonVariant l=msg["target_state"]["light_level"], f=msg["target_state"]["fan_on"];
  const char *result="rejected";
  bool duplicate=false;
  for(const auto &past:seen) if(past==id) duplicate=true;
  bool validWindow=false;
  for(int offset=-3;offset<=1;offset++){
    if(issued==timestamp(now+offset) && expiry==timestamp(now+offset+4)){
      validWindow=true;
      break;
    }
  }
  if(!validWindow || now<1700000000 || expiry.length()!=20 || issued.length()!=20 ||
     issued>timestamp(now+1) || issued<timestamp(now-4) ||
     expiry<=timestamp(now) || expiry>timestamp(now+4)){
    result="expired";
  } else if(l.is<int>() && !l.is<bool>() && l.as<int>()>=0 && l.as<int>()<=3 && f.is<bool>()){
    if(!duplicate){
      seen[cursor++%32]=id;
      outputs(l.as<int>(),f.as<bool>());
      lastCommand=millis();
    }
    result="executed";
  } else ack["reason"]="INVALID_ACTION";
  ack["command_id"]=id;
  ack["result"]=result;
  ack["actual_state"]["light_level"]=level;
  ack["actual_state"]["fan_on"]=fan;
  sendDoc(ackTopic,ack);
  reportState();
}

static void eventHandler(void*,esp_event_base_t,int32_t eventId,void *data){
  auto e=static_cast<esp_mqtt_event_handle_t>(data);
  if(eventId==MQTT_EVENT_CONNECTED){
    esp_mqtt_client_subscribe(e->client,commandTopic,1);
    online=true;
  } else if(eventId==MQTT_EVENT_DISCONNECTED){
    online=false;
  } else if(eventId==MQTT_EVENT_DATA && !e->retain &&
       e->topic_len==strlen(commandTopic) && !memcmp(e->topic,commandTopic,e->topic_len)
       && e->data_len==e->total_data_len && e->data_len>0 && e->data_len<768){
    Packet packet={};
    memcpy(packet.data,e->data,e->data_len);
    xQueueSend(commands,&packet,0);
  }
}
void setup(){
  Serial.begin(115200);
  pinMode(FAN_PIN,OUTPUT);
  pinMode(PIR_PIN,INPUT);
  ledcSetup(0,5000,8);
  ledcAttachPin(LED_PIN,0);
  outputs(0,false);
  if(!strlen(WIFI_NAME)||!strlen(BROKER_URI)) return;
  Wire.begin();
  hasSht=sht.begin(0x44);
  hasLux=lux.begin();
#ifdef ENABLE_INA219
  hasMeter=meter.begin();
#endif
  commands=xQueueCreate(6,sizeof(Packet));
  if(!commands) return;
  WiFi.begin(WIFI_NAME,WIFI_SECRET);
  configTime(0,0,TIME_SERVER);
  esp_mqtt_client_config_t cfg={};
  cfg.uri=BROKER_URI;
  cfg.client_id=device;
  client=esp_mqtt_client_init(&cfg);
  if(!client) return;
  esp_mqtt_client_register_event(client,MQTT_EVENT_ANY,eventHandler,nullptr);
  esp_mqtt_client_start(client);
}
void loop(){
  delay(25);
  const uint32_t now=millis();
  if(!online||WiFi.status()!=WL_CONNECTED||time(nullptr)<1700000000){
    outputs(0,false);
    if(commands) xQueueReset(commands);
    return;
  }
  if((level||fan) && now-lastCommand>=30000){
    outputs(0,false);
    reportState();
  }
  Packet packet;
  if(xQueueReceive(commands,&packet,0)) handleCommand(packet);
  if(!lastReport||now-lastReport>=5000){
    lastReport=now;
    telemetry();
    reportState();
  }
  if(!lastHeartbeat||now-lastHeartbeat>=30000){
    lastHeartbeat=now;
    JsonDocument doc;
    doc["status"]=hasSht&&hasLux?"healthy":"degraded";
    doc["uptime_s"]=now/1000;
    sendDoc(heartTopic,doc);
  }
}
