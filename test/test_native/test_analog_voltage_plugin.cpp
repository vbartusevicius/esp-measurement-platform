#include <gtest/gtest.h>
#include "AnalogVoltagePlugin.h"
#include "HAL.h"
#include "Storage.h"
#include "Logger.h"

class VoltageHal : public HAL {
public:
    int millivolts = 0;
    void pinMode(uint8_t, uint8_t) override {}
    int analogReadMilliVolts(uint8_t) override { return millivolts; }
    unsigned long millis() override { return FakeHAL::currentMillis; }
};

class AnalogVoltagePluginTest : public ::testing::Test {
protected:
    VoltageHal hal;
    Storage storage;
    Logger logger;
    AnalogVoltagePlugin plugin;

    void SetUp() override {
        storage.begin();
        storage.reset();
        FakeHAL::currentMillis = 0;
    }
};

TEST_F(AnalogVoltagePluginTest, DefaultsMapAHalfScalePressureTransducer)
{
    // 781 mV at the ADC x 3.2 (22k/10k divider) = 2.5 V: mid-scale of 0.5-4.5 V / 0-10 bar
    hal.millivolts = 781;
    plugin.setup(&hal, &storage, &logger, nullptr);
    plugin.loop();

    ScreenModel screen;
    ASSERT_TRUE(plugin.getScreen(screen));
    EXPECT_STREQ(screen.title, "PRES");
    EXPECT_STREQ(screen.unit, "bar");
    EXPECT_NEAR(screen.value, 5.0f, 0.01f);
    EXPECT_TRUE(screen.valid);
    EXPECT_STREQ(screen.signal.c_str(), "2.50V");
    EXPECT_FLOAT_EQ(screen.scaleMax, 10.0f);
}

TEST_F(AnalogVoltagePluginTest, OpenWireIsAFault)
{
    hal.millivolts = 10;
    plugin.setup(&hal, &storage, &logger, nullptr);
    plugin.loop();

    ScreenModel screen;
    plugin.getScreen(screen);
    EXPECT_FALSE(screen.valid);
    EXPECT_FALSE(screen.sensorOk);
}

TEST_F(AnalogVoltagePluginTest, CustomRangeUnitAndTitle)
{
    storage.saveParameter(AnalogVoltagePlugin::PARAM_VOLTAGE_MIN, String("0"));
    storage.saveParameter(AnalogVoltagePlugin::PARAM_VOLTAGE_MAX, String("3.2"));
    storage.saveParameter(AnalogVoltagePlugin::PARAM_VALUE_MAX, String("150"));
    storage.saveParameter(AnalogVoltagePlugin::PARAM_VALUE_UNIT, String("psi"));
    storage.saveParameter(AnalogVoltagePlugin::PARAM_TITLE, String("PUMPX"));
    hal.millivolts = 500;   // 1.6 V input = half of 0-3.2 V
    plugin.setup(&hal, &storage, &logger, nullptr);
    plugin.loop();

    ScreenModel screen;
    plugin.getScreen(screen);
    EXPECT_STREQ(screen.title, "PUMP");
    EXPECT_STREQ(screen.unit, "psi");
    EXPECT_NEAR(screen.value, 75.0f, 0.01f);
}

TEST_F(AnalogVoltagePluginTest, KindFollowsTheUnit)
{
    hal.millivolts = 781;
    plugin.setup(&hal, &storage, &logger, nullptr);
    plugin.loop();
    ScreenModel pressure;
    plugin.getScreen(pressure);
    EXPECT_STREQ(pressure.kind, "pressure");

    storage.saveParameter(AnalogVoltagePlugin::PARAM_VALUE_UNIT, String("%RH"));
    plugin.setup(&hal, &storage, &logger, nullptr);
    plugin.loop();
    ScreenModel generic;
    plugin.getScreen(generic);
    EXPECT_STREQ(generic.kind, "voltage");
}

TEST_F(AnalogVoltagePluginTest, DetectsPumpCyclesAndShortCyclingFromRawSamples)
{
    plugin.setup(&hal, &storage, &logger, nullptr);
    auto barToAdcMv = [](float bar) {
        const float sensorV = 0.5f + (bar / 10.0f) * 4.0f;
        return (int)(sensorV * 1000.0f / AnalogVoltagePlugin::DIVIDER + 0.5f);
    };

    // Simulate a 40 s short-cycling pump (2.8 -> 4.2 bar every 40 s, sampled every 5 s)
    const float pattern[8] = {4.2f, 3.9f, 3.6f, 3.3f, 3.0f, 2.8f, 3.5f, 4.2f};
    for (int i = 0; i < 24; i++) {
        FakeHAL::currentMillis = (unsigned long)i * 5000UL;
        hal.millivolts = barToAdcMv(pattern[i % 8]);
        plugin.loop();
    }

    std::vector<StatEntry> stats;
    plugin.getStats(stats);
    auto findStat = [&](const char* key) -> float {
        for (const StatEntry& s : stats) if (String(s.key) == String(key)) return s.numericValue;
        return -999.0f;
    };

    EXPECT_NEAR(findStat("cycle_cut_in"), 2.8f, 0.1f);
    EXPECT_NEAR(findStat("cycle_cut_out"), 4.2f, 0.1f);
    EXPECT_NEAR(findStat("cycle_period_s"), 40.0f, 5.0f);
    EXPECT_NEAR(findStat("cycle_fill_s"), 10.0f, 5.0f);
    EXPECT_GT(findStat("sigma"), 0.2f);
    EXPECT_GT(findStat("rate_per_min"), 0.0f);
}

TEST_F(AnalogVoltagePluginTest, SteadyPressureEmitsStabilityWithoutBogusCycles)
{
    plugin.setup(&hal, &storage, &logger, nullptr);
    hal.millivolts = 625;   // 2.0 V -> 3.75 bar steady
    for (int i = 0; i < 12; i++) {
        FakeHAL::currentMillis = (unsigned long)i * 5000UL;
        plugin.loop();
    }

    std::vector<StatEntry> stats;
    plugin.getStats(stats);
    auto hasStat = [&](const char* key) {
        for (const StatEntry& s : stats) if (String(s.key) == String(key)) return true;
        return false;
    };

    EXPECT_TRUE(hasStat("rate_per_min"));
    EXPECT_TRUE(hasStat("sigma"));
    EXPECT_FALSE(hasStat("cycle_cut_in"));
    EXPECT_FALSE(hasStat("cycle_cut_out"));
    EXPECT_FALSE(hasStat("cycle_period_s"));
}

TEST_F(AnalogVoltagePluginTest, DisconnectedSensorOmitsDerivedDiagnostics)
{
    plugin.setup(&hal, &storage, &logger, nullptr);
    hal.millivolts = 625;
    for (int i = 0; i < 6; i++) {
        FakeHAL::currentMillis = (unsigned long)i * 5000UL;
        plugin.loop();
    }
    hal.millivolts = 10;   // open wire fault
    FakeHAL::currentMillis = 35000UL;
    plugin.loop();

    std::vector<StatEntry> stats;
    plugin.getStats(stats);
    for (const StatEntry& s : stats) {
        EXPECT_NE(String(s.key), String("rate_per_min"));
        EXPECT_NE(String(s.key), String("sigma"));
        EXPECT_NE(String(s.key), String("cycle_cut_in"));
    }
}
