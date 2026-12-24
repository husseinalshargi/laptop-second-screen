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

    // The distance between two laptops, and more of it while a code is between them
    readonly property int step: 210
    readonly property int wide: 380

    // Everything on the desk moves with these two: how wide it is, and where its middle is.
    // KEEP the size of the window out of them, or the laptops fly around when it opens and when it gets another size.
    property real span: pairing ? 190 + wide : 215 + step * (rightmost - leftmost)
    property real middle: pairing ? newcomer * wide / 2 : step * (leftmost + rightmost) / 2
    Behavior on span { Glide {} }
    Behavior on middle { Glide {} }

    // The drawing gets smaller when there is not enough room for all laptops. The texts never do.
    readonly property real fit: Math.min(1, width / span)

    // The hinge of this laptop. A figure reaches from 25 before its hinge to 112 behind it.
    readonly property real home: width / 2 - (43 + middle) * fit

    // The height of the table. Below it, there has to be room for a name, three lines and a switch, also with a big font.
    readonly property real ground: Math.min(height / 2 + 10, height - 62 - 4 * letters.height)
    FontMetrics { id: letters; font: Kirigami.Theme.defaultFont }

    // The table. All laptops stand on it, also the ones behind the others.
    Rectangle {
        z: -100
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
    }
    PlasmaComponents.Label {
        x: root.home + 43 * root.fit - width / 2
        y: root.ground + 20
        text: "This laptop"
        font.bold: true
    }

    // The place of a laptop that nobody has added yet
    Outline {
        x: root.home + (root.typing ? root.wide : -root.step) * root.fit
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
