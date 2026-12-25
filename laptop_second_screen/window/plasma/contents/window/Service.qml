// The connection to the app's service. It knows all laptops and does the work.
import QtQuick
import org.kde.plasma.workspace.dbus as DBus

Item {
    id: service

    readonly property string name: "io.github.husseinalshargi.LaptopSecondScreen"

    // It is there when it has answered, and away when it did not come for a while
    property bool there: false
    property bool away: false
    property string page: ""
    property string code: ""
    property string keys: ""
    property bool autostart: false
    property int quality: 0
    property bool control: false
    property string version: ""
    property alias laptops: laptops
    property string seen: ""

    ListModel { id: laptops }

    // Asks for one thing. The texts are the arguments.
    function ask(member, texts = [], done = () => {}) {
        const reply = DBus.SessionBus.asyncCall({
            service: service.name, path: "/", iface: service.name, member: member, arguments: texts
        });
        reply.finished.connect(() => {
            // The window may be closed already when the answer comes
            if (service) {
                done(reply.isError ? null : reply.value);
            }
            reply.destroy();
        });
    }

    // Waits for something new. The service answers when there is something, or after some seconds.
    function listen() {
        ask("Next", [seen], answer => {
            there = answer !== null;
            if (!there) {
                // It may have been away only for a moment, so let it tell everything again
                seen = "";
                again.start();
                return;
            }

            // KEEP this order. A new "seen" makes the desk look at the list again, so the list has to be new already.
            if (answer !== seen) {
                show(JSON.parse(answer));
                seen = answer;
            }
            listen();
        });
    }

    // KEEP changing the list instead of making a new one, or the lids and lights jump instead of moving
    function show(desk) {
        page = desk.page;
        code = desk.code;
        keys = desk.keys;
        autostart = desk.autostart;
        quality = desk.quality;
        control = desk.control;
        version = desk.version;
        for (let at = laptops.count - 1; at >= 0; --at) {
            if (!desk.laptops.some(laptop => laptop.number === laptops.get(at).number)) {
                laptops.remove(at);
            }
        }
        desk.laptops.forEach((laptop, at) => {
            if (at < laptops.count && laptops.get(at).number === laptop.number) {
                laptops.set(at, laptop);
            } else {
                laptops.insert(at, laptop);
            }
        });
    }

    // KDE has another layout for every set of screens. So look at the places again when somebody plugs in a monitor,
    // and when a screen gets another size or scale, because that leaves a hole beside it.
    readonly property string screens: Array.from(Qt.application.screens, it => `${it.width}x${it.height}`).join()
    onScreensChanged: if (there) ask("Arrange")

    // The app does not run all the time, for example when it does not start with the desktop
    DBus.DBusServiceWatcher {
        id: watcher
        watchedService: service.name
        onRegisteredChanged: {
            again.stop();
            if (registered) {
                service.listen();
            }
        }
    }
    Timer {
        id: again
        interval: 2000
        onTriggered: if (watcher.registered) service.listen()
    }

    // After a crash it is back in a moment, so only say something when it stays away
    onThereChanged: if (there) away = false
    Timer {
        interval: 5000
        running: !service.there
        onTriggered: service.away = true
    }
}
