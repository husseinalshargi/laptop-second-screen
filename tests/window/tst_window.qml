// Uses the window like a user does: looks at it, clicks and types. A stand-in plays the app's service.
//
//     QT_QPA_PLATFORM=offscreen /usr/lib/qt6/bin/qmltestrunner -input tests/window
import QtQuick
import QtQuick.Templates as T
import QtTest
import "../../laptop_second_screen/window/plasma/contents/window" as App

TestCase {
    id: test
    name: "Window"
    when: windowShown
    visible: true
    width: 1000
    height: 700

    readonly property var kitchen: laptop(1, "kitchen", "left", "on", "On")
    readonly property var attic: laptop(2, "attic", "right", "off", "Off")
    readonly property string longProblem: "GStreamer's plugin for PipeWire is missing. Open the app again, then it brings the plugin."

    // How long the slowest movement takes, and a bit more
    readonly property int still: 700

    property App.Pages pages
    property App.Service service

    Component {
        id: serviceComponent
        App.Service {
            property var asked: []
            property string answer: ""

            // Writes down what the window asks for, and nobody else hears it
            function ask(member, texts = [], done = () => {}) {
                if (member !== "Next") {
                    asked.push([member, ...texts].join(" "));
                    done(answer);
                }
            }
        }
    }
    Component {
        id: pagesComponent
        App.Pages {}
    }

    function laptop(number, name, side, doing, text, role = "main") {
        return { number, name, side, doing, text, role };
    }

    // What the app's service says to the window
    function tell(laptops, more = {}) {
        const desk = Object.assign({ page: "share", code: "", keys: "Meta+Shift+P", autostart: true, quality: 25, control: false,
                                     version: "1.0", laptops }, more);
        service.show(desk);
        service.seen = JSON.stringify(desk);
        service.there = true;
    }

    function open(laptops, more = {}, width = 680, height = 500) {
        // The service is there first, because the icon in the bar needs it all the time
        service = serviceComponent.createObject(test);
        tell(laptops, more);
        pages = pagesComponent.createObject(test, { service, width, height });
        pages.start();
    }

    function init() {
        failOnWarning(/contents.window/);
    }
    function cleanup() {
        pages.destroy();
        service.destroy();
    }

    // Everything that the user can see at the moment
    function visibleItems(item = pages, found = []) {
        if (item.visible && item.opacity > 0) {
            found.push(item);
            Array.from(item.children).forEach(child => visibleItems(child, found));
        }
        return found;
    }
    function find(what) {
        return visibleItems().find(typeof what === "string" ? item => item.text === what : what);
    }
    function see(what) {
        tryVerify(() => find(what), 1000, `the user has to see ${what}`);

        // Qt puts everything into its place right before it draws the next picture
        waitForPolish(test.Window.window);
        return find(what);
    }
    function place(what) {
        const { x, y } = see(what).mapToItem(pages, 0, 0);
        return `${Math.round(x)}, ${Math.round(y)}`;
    }
    function click(what) {
        mouseClick(see(what));
    }
    function clickSwitch() {
        click(item => item instanceof T.Switch);
    }
    readonly property var codeField: item => item instanceof T.TextField

    function test_opening_is_calm() {
        open([kitchen, attic]);
        const first = [place("kitchen"), place("This laptop"), place("attic")];
        wait(still);
        compare([place("kitchen"), place("This laptop"), place("attic")], first);
    }

    function test_another_size_moves_nothing() {
        open([kitchen, attic]);
        pages.width = 900;
        pages.height = 600;
        const first = [place("kitchen"), place("This laptop"), place("attic")];
        wait(still);
        compare([place("kitchen"), place("This laptop"), place("attic")], first);
    }

    function test_opens_with_what_this_laptop_does() {
        open([laptop(1, "study", "right", "on", "On", "second")], { page: "receive" });
        verify(find("study"), "the main laptop is there at once");
        wait(still);
        verify(find("study"));
    }

    function test_changing_the_mode() {
        open([kitchen]);
        click("Receive");
        const field = see(codeField);
        tryVerify(() => field.activeFocus, 1000, "the user can type at once");
        tryVerify(() => !find("kitchen"), 1000, "the other desk has to go");
        keyClick(Qt.Key_K);
        compare(field.text, "k");

        // The popup opens again. Nobody has clicked, so only the window itself can take the keys away from the field.
        pages.start();
        see("kitchen");
        tryVerify(() => !find(codeField));
        keyClick(Qt.Key_7);
        compare(field.text, "k", "a hidden field may not get the keys");

        // The same way back with a click
        click("Receive");
        tryVerify(() => field.activeFocus);
        click("Share");
        see("kitchen");
        tryVerify(() => !find(codeField));
    }

    function test_adding_a_laptop() {
        open([]);
        see("Use another laptop as your second screen");
        click("Add a laptop");
        compare(service.asked, ["Add"]);
        tell([laptop(1, "", "right", "waiting", "")], { code: "K7QM-2XRD-9HTB" });
        see("K7QM 2XRD 9HTB");
        verify(!find("Add a laptop"));
        click("Cancel");
        compare(service.asked, ["Add", "Cancel"]);
    }

    function test_others_make_room_for_a_code() {
        open([kitchen, attic]);
        tell([kitchen, attic, laptop(3, "", "right", "waiting", "")], { code: "K7QM-2XRD-9HTB" });
        see("K7QM 2XRD 9HTB");
        tryVerify(() => !find("kitchen") && !find("attic"));

        // Now somebody has typed it
        tell([kitchen, attic, laptop(3, "study", "right", "on", "On")]);
        see("study");
        see("kitchen");
        verify(!find("K7QM 2XRD 9HTB"));
        wait(still);
        const [first, second, third, fourth] = ["kitchen", "This laptop", "attic", "study"]
            .map(name => see(name).mapToItem(pages, 0, 0).x);
        verify(first < second && second < third && third < fourth, "each one has its place");
    }

    function test_typing_a_code() {
        open([], { page: "receive" });
        const field = see(codeField);
        field.forceActiveFocus();
        field.text = "k7qm 2xrd 9ht";
        service.answer = "The code has 12 letters and numbers.";
        keyClick(Qt.Key_Return);
        compare(service.asked, ["Join k7qm 2xrd 9ht"]);
        see("The code has 12 letters and numbers.");

        // Going on goes away from the old mistake
        keyClick(Qt.Key_B);
        verify(!find("The code has 12 letters and numbers."));
        service.answer = "";
        click("Connect");
        compare(service.asked[1], "Join k7qm 2xrd 9htb");
        compare(field.text, "");
    }

    function test_the_switch_answers_at_once() {
        open([kitchen]);
        clickSwitch();
        compare(service.asked, ["Turn 1 off"]);
        verify(find("Off"), "the window does not wait for the service");
        tell([laptop(1, "kitchen", "left", "off", "Off")]);
        clickSwitch();
        compare(service.asked[1], "Turn 1 on");
        verify(find("Connecting"));
        tell([laptop(1, "kitchen", "left", "waiting", "Not here at the moment")]);
        verify(find("Connecting"), "the old state may not come back for a moment");
        tell([kitchen]);
        verify(find("On"));
    }

    function test_the_switch_is_always_there_data() {
        return [
            { tag: "window", width: 680, height: 500 },
            { tag: "smallest window", width: 680, height: 400 },
            { tag: "popup in the bar", width: 396, height: 370 },
        ];
    }
    function test_the_switch_is_always_there({ width, height }) {
        open([kitchen, laptop(2, "attic", "right", "problem", longProblem)], {}, width, height);
        const bottom = see("Add a laptop").mapToItem(pages, 0, 0).y;
        const switches = visibleItems().filter(item => item instanceof T.Switch);
        compare(switches.length, 2);
        for (const control of switches) {
            verify(control.mapToItem(pages, 0, control.height).y <= bottom, "the switch is above the buttons");
        }
    }

    function test_settings() {
        open([kitchen]);
        click("Settings");
        click("Start the second screen");
        compare(service.asked, ["Autostart off"]);

        // It shows what is true and not what was clicked
        verify(see("Start the second screen").checked);
        tell([kitchen], { autostart: false });
        verify(!see("Start the second screen").checked);
        click("Can click and type here");
        compare(service.asked[1], "Control on");
        verify(!see("Can click and type here").checked);
        tell([kitchen], { control: true });
        verify(see("Can click and type here").checked);
        click("Best, up to 50 Mbit/s");
        compare(service.asked[2], "Quality 50");
        click("Done");
        see("kitchen");
    }

    function test_settings_of_a_laptop_that_receives() {
        open([laptop(1, "study", "right", "on", "On", "second")], { page: "receive" });
        click("Settings");
        see("Start the second screen");
        verify(!find("Can click and type here"), "only the laptop that shares can allow this");
    }

    function test_names_are_only_text() {
        open([laptop(1, "<b>kitchen</b>", "left", "on", "On")]);
        compare(see("<b>kitchen</b>").textFormat, Text.PlainText);
    }

    function test_the_app_does_not_run() {
        open([kitchen]);
        service.there = false;
        service.away = true;
        see("The app is not running. Open it once from the menu.");
        verify(!find("Add a laptop"), "no button that does nothing");
    }
}
