// SPDX-License-Identifier: BSD-2-Clause-Patent
// Host tests for the choice of the on-screen keyboard and HID keyboard classification.
#include "../OskPolicy.h"
#include <cassert>
#include <cstdio>
#include <initializer_list>

static void testDeviceClassification() {
    const char *const usb = "AppleUserHIDDevice";
    // Non-keyboard HID devices and boundary usages are ignored.
    assert(!osk_is_external_keyboard(false, usb, "USB", 1u, 2u));
    assert(!osk_is_external_keyboard(false, usb, "USB", 0u, 0u));
    assert(!osk_is_external_keyboard(false, usb, "USB", 0u, 6u));
    assert(!osk_is_external_keyboard(false, usb, "USB", 1u, 0u));
    assert(!osk_is_external_keyboard(false, usb, "USB", 1u, 7u));   // Keypad (not Keyboard)
    assert(!osk_is_external_keyboard(false, usb, "USB", 2u, 6u));   // Non-Generic-Desktop page
    assert(!osk_is_external_keyboard(false, usb, "USB", 6u, 1u));   // Swapped page/usage

    // The tablet's own cover, published whether it is on or off and without Built-In, never counts as external.
    assert(!osk_is_external_keyboard(false, "ShengKeyboardCover", "I2C", 1u, 6u));
    assert(!osk_is_external_keyboard(false, "ShengKeyboardCover", "", 1u, 6u));
    // Built-In wins over transport.
    assert(!osk_is_external_keyboard(true, usb, "SPI", 1u, 6u));
    assert(!osk_is_external_keyboard(true, usb, "Bluetooth", 1u, 6u));
    // Software/virtual keyboards never suppress OSK.
    assert(!osk_is_external_keyboard(false, usb, "Virtual", 1u, 6u));

    // Mice, pointers, gamepads, consumer remotes, digitizers.
    assert(!osk_is_external_keyboard(false, usb, "Bluetooth Low Energy", 1u, 2u));
    assert(!osk_is_external_keyboard(false, usb, "Bluetooth Low Energy", 1u, 1u));
    assert(!osk_is_external_keyboard(false, usb, "Bluetooth", 1u, 5u));
    assert(!osk_is_external_keyboard(false, usb, "Bluetooth Low Energy", 12u, 1u));
    assert(!osk_is_external_keyboard(false, usb, "USB", 13u, 2u));

    // Real external USB and Bluetooth keyboards count; a missing class name or transport does not hide them.
    assert(osk_is_external_keyboard(false, usb, "USB", 1u, 6u));
    assert(osk_is_external_keyboard(false, usb, "Bluetooth Low Energy", 1u, 6u));
    assert(osk_is_external_keyboard(false, "", "", 1u, 6u));
}

static void testRules() {
    // Every row of the rules, with each of the facts a row does not look at both ways.
    for (unsigned bits = 0; bits < 32; ++bits) {
        for (const auto touchKeyboard : {OSK_TOUCH_ABSENT, OSK_TOUCH_STARTING, OSK_TOUCH_THERE, OSK_TOUCH_FAILED}) {
            const bool switchControl = bits & 1, keyboard = bits & 2, loginWindow = bits & 4, locked = bits & 8, touchOnLock = bits & 16;
            OskTarget want;
            if (switchControl) want = {OSK_LEAVE, false, OSK_LEAVE};
            else if (keyboard) want = {OSK_OFF, false, OSK_OFF};
            else if (loginWindow) want = {OSK_LEAVE, false, OSK_ON};
            else if (locked && touchKeyboard != OSK_TOUCH_THERE) want = {OSK_ON, false, OSK_ON};
            else if (locked && touchOnLock) want = {OSK_LEAVE, true, OSK_OFF};
            else if (locked) want = {OSK_LEAVE, false, OSK_ON};
            else if (touchKeyboard == OSK_TOUCH_FAILED) want = {OSK_ON, false, OSK_ON};
            else want = {OSK_ON, false, OSK_OFF};
            const OskTarget target = osk_target({switchControl, keyboard, loginWindow, locked, touchKeyboard, touchOnLock});
            assert(target.touch == want.touch && target.lockScreen == want.lockScreen && target.system == want.system);
            // Without a keyboard there is always one on the screen when a password is to be typed, and never both.
            if (!switchControl && !keyboard && (loginWindow || locked)) assert(target.lockScreen != (target.system == OSK_ON));
        }
    }
}

// The daemon starts the touch keyboard once, and only where it is wanted: after a failure the system does.
static void testStart() {
    OskTouchKeyboard touch = OSK_TOUCH_ABSENT;
    assert(!osk_starts_touch(&touch, false) && touch == OSK_TOUCH_ABSENT);
    assert(osk_starts_touch(&touch, true) && touch == OSK_TOUCH_STARTING);
    for (const auto state : {OSK_TOUCH_STARTING, OSK_TOUCH_THERE, OSK_TOUCH_FAILED}) {
        touch = state;
        assert(!osk_starts_touch(&touch, true) && touch == state);
    }
    // Unlocking gives a failed one another start, and leaves the others alone.
    for (const auto state : {OSK_TOUCH_ABSENT, OSK_TOUCH_STARTING, OSK_TOUCH_THERE, OSK_TOUCH_FAILED}) {
        touch = state;
        osk_unlocked(&touch, false);
        assert(touch == (state == OSK_TOUCH_FAILED ? OSK_TOUCH_ABSENT : state));
        touch = state;
        osk_unlocked(&touch, true);
        assert(touch == (state == OSK_TOUCH_FAILED ? OSK_TOUCH_THERE : state));
    }
}

// The system's keyboard through SEQUENCE: what is wanted, whether the setting is on and the program runs, whether it has to be switched.
struct Step {
    OskState wanted;
    bool enabled, running, switches;
};

static void testSystemKeyboard() {
    const Step sequence[] = {
        {OSK_OFF, true, true, true},       // at startup with a keyboard attached, still on from the last session
        {OSK_OFF, true, true, false},      // the user opened it
        {OSK_OFF, false, false, false},    // and closed it
        {OSK_ON, false, false, true},      // the only way to type
        {OSK_ON, true, true, false},
        {OSK_ON, false, false, true},      // the user closed it: it comes back
        {OSK_ON, true, false, true},       // its program ended, or never started
        {OSK_OFF, true, true, true},       // the touch keyboard or a real one is there
        {OSK_LEAVE, false, false, false},  // Switch Control is on
        {OSK_LEAVE, true, true, false},
        {OSK_ON, false, true, true},
        {OSK_OFF, false, true, true},      // the program without the setting goes too
    };
    OskState last = OSK_LEAVE;
    for (const Step &step : sequence) assert(osk_switches(&last, step.wanted, step.enabled, step.running) == step.switches);
    // The login page after a restart: the setting is still on from the time before, and nothing runs yet (start 35).
    last = OSK_LEAVE;
    assert(osk_switches(&last, OSK_ON, true, false));
}

int main() {
    testDeviceClassification();
    testRules();
    testStart();
    testSystemKeyboard();
    std::puts("osk policy PASS");
    return 0;
}
