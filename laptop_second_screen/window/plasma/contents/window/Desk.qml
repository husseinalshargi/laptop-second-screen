// The desk of one mode, with this laptop and the others. What stands there depends on the situation.
import QtQuick
import org.kde.kirigami as Kirigami
import org.kde.plasma.components as PlasmaComponents

Item {
    id: root

    required property Service service

    // Here this laptop either shares its screen or receives one. The desk only shows the laptops for that.
    required property bool receiving
    readonly property var mine: {
        service.seen; // KEEP this line. It lets this run again with every change.
        const found = [];
        for (let at = 0; at < service.laptops.count; ++at) {
            const { number, role, name, side, text } = service.laptops.get(at);
            if ((role === "second") === receiving) {
                found.push({ number, name, side, text });
            }
        }
        return found;
    }

    // What is going on: nobody is there yet, showing a code, typing a code, waiting after that, or everyday life
    readonly property bool empty: service.there && !receiving && !mine.length
    readonly property bool adding: !receiving && service.code !== ""
    readonly property bool typing: service.there && receiving && !mine.length
    readonly property bool typed: receiving && mine.length > 0 && mine[0].name === ""
    readonly property bool pairing: adding || typing || typed
    readonly property bool settled: mine.length > 0 && !pairing

    signal connect()

    // How many places each laptop is away from this one. Laptops on the left count backwards.
    readonly property var offsets: {
        const found = {};
        let left = 0, right = 0;
        for (const laptop of mine) {
            found[laptop.number] = !receiving && laptop.side === "left" ? --left : ++right;
        }
        return found;
    }
    readonly property int leftmost: Math.min(empty ? -1 : 0, ...Object.values(offsets))
    readonly property int rightmost: Math.max(0, ...Object.values(offsets))

    // Where a laptop will stand that has not been here yet: 1 is right, -1 is left, and 0 means that there is none
    readonly property int newcomer: typing ? 1 : Math.sign(offsets[mine.find(it => it.name === "")?.number] ?? 0)

    // The drawing gets smaller when there is not enough room for all laptops. The texts never do.
    readonly property real needed: 190 + (root.pairing ? 380 : 210 * (root.rightmost - root.leftmost))
    readonly property real fit: Math.min(1, width / needed)

    // The distance between two laptops, and more of it while a code is between them
    readonly property real step: 210 * fit
    readonly property real wide: 380 * fit

    // All laptops together stand in the middle. A figure reaches from 25 before its hinge to 112 behind it.
    readonly property real middle: root.pairing ? root.newcomer * wide / 2 : step * (root.leftmost + root.rightmost) / 2
    readonly property real home: width / 2 - 43 * fit - middle

    // The figures are 110 high, and the names and switches below them need about as much
    readonly property real ground: Math.max(195, height / 2 + 10)

    // The table
    Rectangle {
        anchors { left: parent.left; right: parent.right; top: parent.top; bottom: parent.bottom }
        anchors.topMargin: root.ground + 8 * root.fit
        color: Qt.alpha(Kirigami.Theme.textColor, 0.045)
    }

    Repeater {
        model: root.service.laptops
        delegate: Laptop { desk: root }
    }

    // This laptop
    Figure {
        x: root.home
        y: root.ground
        scale: root.fit
        openness: 1
        coloured: true
        tip: root.receiving ? "#7df3d3" : "#ffd76e"
        bend: root.receiving ? "#4bcfba" : "#ffa65a"
        front: root.receiving ? "#14a098" : "#ff7043"
        Behavior on x { Glide {} }
    }
    PlasmaComponents.Label {
        x: root.home + 43 * root.fit - width / 2
        y: root.ground + 20
        text: "This laptop"
        font.bold: true
        Behavior on x { Glide {} }
    }

    // The place of a laptop that nobody has added yet
    Outline {
        x: root.home + (root.typing ? root.wide : -root.step)
        y: root.ground
        scale: root.fit
        visible: root.empty || root.typing
        color: root.typing ? "#ffa65a" : "#4bcfba"
    }

    Code {
        desk: root
        fit: root.fit
        width: parent.width
        y: root.ground
    }
}
