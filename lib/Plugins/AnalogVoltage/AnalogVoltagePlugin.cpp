#include "AnalogVoltagePlugin.h"
#include <cmath>
#include <cstring>
#include "AnalogVoltageConverter.h"
#include "HAL.h"
#include "Logger.h"
#include "Settings.h"

static bool isPressureUnit(const char* unit)
{
    static const char* units[] = {"bar", "mbar", "cbar", "kPa", "hPa", "Pa", "MPa", "psi", "mmHg", "inHg"};
    for (const char* candidate : units) {
        if (strcmp(unit, candidate) == 0) return true;
    }
    return false;
}

const char* AnalogVoltagePlugin::getId() const { return "analog_voltage"; }
const char* AnalogVoltagePlugin::getName() const { return "Pressure / 0-10 V Sensor"; }

void AnalogVoltagePlugin::setup(HAL* hal, Settings* storage, Logger* logger, LedController* led)
{
    this->hal = hal;
    this->storage = storage;
    this->logger = logger;

    this->voltageMin = this->storage->getParameter(PARAM_VOLTAGE_MIN, "0.5").toFloat();
    this->voltageMax = this->storage->getParameter(PARAM_VOLTAGE_MAX, "4.5").toFloat();
    this->valueMin = this->storage->getParameter(PARAM_VALUE_MIN, "0").toFloat();
    this->valueMax = this->storage->getParameter(PARAM_VALUE_MAX, "10").toFloat();
    this->unit = this->storage->getParameter(PARAM_VALUE_UNIT, "bar");
    this->title = this->storage->getParameter(PARAM_TITLE, "PRES");
    if (this->title.length() > 4) this->title = this->title.substring(0, 4);
    this->decimals = this->storage->getParameter(PARAM_DECIMALS, "1").toInt();
    if (this->decimals < 0) this->decimals = 0;
    if (this->decimals > 3) this->decimals = 3;
    int interval = this->storage->getParameter(PARAM_SAMPLING_INTERVAL, "5").toInt();
    this->samplingIntervalSec = interval < 1 ? 1 : interval;

    this->sampled = false;
    this->recentCount = 0;
    this->recentHead = 0;
    this->trend.reset();
    this->extremes.reset();
    this->history.reset();
    this->hal->pinMode(INPUT_PIN, INPUT);
}

void AnalogVoltagePlugin::pushRecent(float val, unsigned long now)
{
    this->recent[this->recentHead] = {val, now};
    this->recentHead = (this->recentHead + 1) % RECENT_CAPACITY;
    if (this->recentCount < RECENT_CAPACITY) this->recentCount++;
}

const AnalogVoltagePlugin::Sample& AnalogVoltagePlugin::recentAt(int idx) const
{
    const int start = (this->recentHead - this->recentCount + RECENT_CAPACITY) % RECENT_CAPACITY;
    return this->recent[(start + idx) % RECENT_CAPACITY];
}

void AnalogVoltagePlugin::loop()
{
    long sum = 0;
    for (int i = 0; i < OVERSAMPLE; i++) sum += this->hal->analogReadMilliVolts(INPUT_PIN);
    this->inputVolts = AnalogVoltageConverter::pinToInputVolts((int)(sum / OVERSAMPLE), DIVIDER);
    this->sensorConnected = AnalogVoltageConverter::isConnected(this->inputVolts, this->voltageMin, this->voltageMax);
    this->value = AnalogVoltageConverter::scale(this->inputVolts, this->voltageMin, this->voltageMax, this->valueMin, this->valueMax);
    this->sampled = true;

    if (this->sensorConnected) {
        const unsigned long now = this->hal->millis();
        this->pushRecent(this->value, now);
        this->trend.add(this->value, now);
        this->extremes.update(this->value, now);
        this->history.add(this->value, now);
    }
    this->logger->debug("Voltage read: V=" + String(this->inputVolts, 3) + " value=" + String(this->value, this->decimals) +
                        " sensor=" + String(this->sensorConnected ? "ok" : "fault"));
}

void AnalogVoltagePlugin::getParameterDefs(std::vector<ParameterDef>& defs) const
{
    defs.push_back({PARAM_VOLTAGE_MIN, "Sensor Output at Min (V)", "0.5", ParameterDef::NUMBER, true});
    defs.push_back({PARAM_VOLTAGE_MAX, "Sensor Output at Max (V)", "4.5", ParameterDef::NUMBER, true});
    defs.push_back({PARAM_VALUE_MIN, "Value at Min", "0", ParameterDef::NUMBER, true});
    defs.push_back({PARAM_VALUE_MAX, "Value at Max", "10", ParameterDef::NUMBER, true});
    defs.push_back({PARAM_VALUE_UNIT, "Unit (bar, psi, kPa, V...)", "bar", ParameterDef::TEXT, false});
    defs.push_back({PARAM_DECIMALS, "Decimals", "1", ParameterDef::NUMBER, false});
    defs.push_back({PARAM_TITLE, "Display Title (4 chars)", "PRES", ParameterDef::TEXT, false});
    defs.push_back({PARAM_SAMPLING_INTERVAL, "Sampling Interval (s)", "5", ParameterDef::NUMBER, false});
}

void AnalogVoltagePlugin::getStats(std::vector<StatEntry>& entries) const
{
    entries.push_back({"value", "Value", String(this->value, this->decimals) + " " + this->unit, this->value});
    entries.push_back({"voltage", "Input", String(this->inputVolts, 3) + " V", this->inputVolts});
    entries.push_back({"sensor", "Sensor", this->sensorConnected ? "Connected" : "Disconnected", this->sensorConnected ? 1.0f : 0.0f});

    if (!this->sensorConnected || this->recentCount < 2) return;
    const int n = this->recentCount;
    const int tailN = n < 6 ? n : 6;
    const Sample& tailStart = this->recentAt(n - tailN);
    const Sample& tailEnd = this->recentAt(n - 1);
    const unsigned long dtMs = tailEnd.ms - tailStart.ms;
    if (dtMs > 0) {
        const float ratePerMin = (tailEnd.value - tailStart.value) * 60000.0f / (float)dtMs;
        entries.push_back({"rate_per_min", "Rate", String(ratePerMin, 2) + " " + this->unit + "/min", ratePerMin});
    }
    if (n < 4) return;

    float minV = this->recentAt(0).value, maxV = minV, sum = 0.0f;
    for (int i = 0; i < n; i++) {
        const float v = this->recentAt(i).value;
        if (v < minV) minV = v;
        if (v > maxV) maxV = v;
        sum += v;
    }
    const float mean = sum / (float)n;
    float var = 0.0f;
    for (int i = 0; i < n; i++) {
        const float d = this->recentAt(i).value - mean;
        var += d * d;
    }
    const float sigma = sqrtf(var / (float)n);
    entries.push_back({"sigma", "Stability", String(sigma, 2) + " " + this->unit, sigma});

    const float span = maxV - minV;
    if (span < 0.4f) return;

    const float hyst = (span * 0.28f) > 0.25f ? (span * 0.28f) : 0.25f;
    int dir = 0;
    float extVal = this->recentAt(0).value;
    unsigned long extMs = this->recentAt(0).ms;
    std::vector<Sample> lows, highs;
    for (int i = 1; i < n; i++) {
        const Sample& s = this->recentAt(i);
        if (dir == 0) {
            if (s.value - extVal >= hyst) { lows.push_back({extVal, extMs}); dir = 1; extVal = s.value; extMs = s.ms; }
            else if (extVal - s.value >= hyst) { highs.push_back({extVal, extMs}); dir = -1; extVal = s.value; extMs = s.ms; }
            else if (s.value < extVal) { extVal = s.value; extMs = s.ms; }
        } else if (dir == 1) {
            if (s.value > extVal) { extVal = s.value; extMs = s.ms; }
            else if (extVal - s.value >= hyst) { highs.push_back({extVal, extMs}); dir = -1; extVal = s.value; extMs = s.ms; }
        } else {
            if (s.value < extVal) { extVal = s.value; extMs = s.ms; }
            else if (s.value - extVal >= hyst) { lows.push_back({extVal, extMs}); dir = 1; extVal = s.value; extMs = s.ms; }
        }
    }
    if (lows.empty() || highs.empty()) return;

    float cutIn = 0.0f, cutOut = 0.0f;
    for (const Sample& s : lows) cutIn += s.value;
    for (const Sample& s : highs) cutOut += s.value;
    cutIn /= (float)lows.size();
    cutOut /= (float)highs.size();
    entries.push_back({"cycle_cut_in", "Cut-In", String(cutIn, this->decimals) + " " + this->unit, cutIn});
    entries.push_back({"cycle_cut_out", "Cut-Out", String(cutOut, this->decimals) + " " + this->unit, cutOut});

    const std::vector<Sample>& refs = highs.size() >= 2 ? highs : lows;
    if (refs.size() >= 2) {
        const float periodSec = (float)(refs.back().ms - refs.front().ms) / (float)((refs.size() - 1) * 1000UL);
        entries.push_back({"cycle_period_s", "Cycle Period", String(periodSec, 0) + " s", periodSec});
    }
    for (const Sample& h : highs) {
        if (h.ms > lows.front().ms) {
            const float fillSec = (float)(h.ms - lows.front().ms) / 1000.0f;
            entries.push_back({"cycle_fill_s", "Fill Time", String(fillSec, 0) + " s", fillSec});
            break;
        }
    }
}

bool AnalogVoltagePlugin::getScreen(ScreenModel& model) const
{
    model.kind = isPressureUnit(this->unit.c_str()) ? "pressure" : "voltage";
    model.title = this->title.c_str();
    model.value = this->value;
    model.unit = this->unit.c_str();
    model.decimals = this->decimals;
    model.valid = this->sampled && this->sensorConnected;
    model.scaleMin = this->valueMin;
    model.scaleMax = this->valueMax;
    model.trend = this->trend.values();
    model.trendBucketSec = this->trend.getBucketMs() / 1000UL;
    model.sensorLabel = "SENS";
    model.sensorOk = this->sensorConnected;
    model.raw = String(this->value, this->decimals + 1) + this->unit;
    model.signal = String(this->inputVolts, 2) + "V";
    if (this->extremes.valid()) {
        model.low24 = this->extremes.min();
        model.high24 = this->extremes.max();
    }
    model.lines.push_back({"IN", String(this->inputVolts, 2) + "V"});
    model.lines.push_back({"RNG", String(this->valueMax, 0) + this->unit});
    return true;
}

bool AnalogVoltagePlugin::getChartData(std::vector<float>& points, int& spanSeconds) const
{
    points = this->history.values();
    spanSeconds = (int)(this->history.getBucketMs() / 1000UL);
    return true;
}

void AnalogVoltagePlugin::publishMqtt(MQTTClient& client, const String& baseTopic)
{
    JsonDocument doc;
    doc["value"] = this->value;
    doc["voltage"] = this->inputVolts;
    doc["connected"] = this->sensorConnected;
    HaDiscovery::publishJson(client, baseTopic, doc);
}

void AnalogVoltagePlugin::publishHomeAssistantAutoconfig(MQTTClient& client, const HaDiscoveryContext& ctx)
{
    const char* deviceName = ctx.nameOr("ESP Pressure Sensor");
    const String valueTemplate = "{{ (value_json.value | float) | round(" + String(this->decimals) + ") }}";
    const HaEntity value = {"sensor", "value", "value", this->title.c_str(), valueTemplate.c_str(), this->unit.c_str(),
                            isPressureUnit(this->unit.c_str()) ? "pressure" : nullptr, "mdi:gauge", true, false};
    static const HaEntity diagnostics[] = {
        {"sensor", "voltage", "voltage", "Sensor Voltage", "{{ (value_json.voltage | float) | round(3) }}", "V", "voltage", nullptr, true, true},
        {"binary_sensor", "connected", "connected", "Sensor", "{{ 'ON' if value_json.connected else 'OFF' }}", nullptr, "connectivity", nullptr, false, true},
    };
    HaDiscovery::publish(client, ctx, value, deviceName);
    for (const HaEntity& entity : diagnostics) HaDiscovery::publish(client, ctx, entity, deviceName);
}
