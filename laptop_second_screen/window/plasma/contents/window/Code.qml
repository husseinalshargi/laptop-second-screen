// The code that pairs two laptops. One laptop shows it, and on the other one the user types it.
import QtQuick
import org.kde.kirigami as Kirigami
import org.kde.plasma.components as PlasmaComponents

Item {
    id: code

    required property Item desk
    required property real fit
    property string problem: ""

    visible: desk.service.away || (desk.service.there && !desk.settled)

    Connections {
        target: code.desk
        function onConnect() { code.join(); }
    }

    function join() {
        desk.service.ask("Join", [field.text], answer => {
            problem = answer ?? "That did not work.";
            if (problem === "") {
                field.clear();
            }
        });
    }

    PlasmaComponents.Label {
        width: parent.width
        y: Math.max(4 - code.y, -122 * code.fit - height - 20)
        wrapMode: Text.Wrap
        horizontalAlignment: Text.AlignHCenter
        font.pointSize: Kirigami.Theme.defaultFont.pointSize * 1.15
        text: code.desk.service.away ? "The app is not running. Open it once from the menu."
            : code.desk.empty ? "Use another laptop as your second screen"
            : code.desk.adding ? "Open this app on the other laptop, choose Receive and type this code"
            : code.desk.typed ? code.desk.mine[0].text
            : code.problem || "Type the code that the other laptop shows under Share"
    }

    // The code is in the middle of the light between the two laptops, and moves with it
    readonly property real middle: desk.home + (desk.newcomer * desk.wide / 2 - 12) * fit

    PlasmaComponents.Label {
        x: code.middle - width / 2
        y: -55 * code.fit - height / 2
        visible: code.desk.adding
        text: code.desk.service.code.replace(/-/g, " ")
        font { family: "monospace"; weight: Font.DemiBold; pixelSize: 31 * code.fit; letterSpacing: 1.5 }
    }

    PlasmaComponents.TextField {
        id: field
        x: code.middle - width / 2
        y: -55 * code.fit - height / 2
        visible: code.desk.typing
        width: 310 * code.fit
        horizontalAlignment: TextInput.AlignHCenter
        placeholderText: "XXXX XXXX XXXX"
        font { family: "monospace"; weight: Font.DemiBold; pixelSize: 24 * code.fit; capitalization: Font.AllUppercase; letterSpacing: 1.5 }
        inputMethodHints: Qt.ImhNoPredictiveText | Qt.ImhPreferUppercase
        maximumLength: 20
        onTextEdited: code.problem = ""
        onAccepted: code.join()
        onVisibleChanged: if (visible) forceActiveFocus()
    }
}
