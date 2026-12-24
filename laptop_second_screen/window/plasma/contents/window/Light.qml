// The light between this laptop and another one. It shows that both are connected, and it starts at this laptop.
import QtQuick
import QtQuick.Shapes
import org.kde.kirigami as Kirigami

Shape {
    id: light

    // Where the hinges of both laptops are
    property real from: 0
    property real to: 0
    property bool shining: false

    // The upper edge is as high as an open lid, and leans like one
    property real fit: 1
    readonly property real rise: 109 * fit
    readonly property real lean: 25 * fit
    property real reach: shining ? 1 : 0
    readonly property real end: from + (to - from) * reach

    preferredRendererType: Shape.CurveRenderer
    visible: reach > 0

    Behavior on reach {
        Glide { easing.type: Easing.OutCubic }
    }

    // Warm where it starts, and in the colour of the other laptop where it arrives
    Beam { start: light.from; stop: light.to; tint: "#ffc766"; strength: 0.62 }
    Beam { start: light.to; stop: light.from; tint: "#7df3d3"; strength: 0.42 }

    component Beam: ShapePath {
        id: beam
        property real start
        property real stop
        property color tint
        property real strength

        strokeWidth: -1
        fillGradient: LinearGradient {
            x1: beam.start; x2: beam.stop
            GradientStop { position: 0; color: Qt.alpha(beam.tint, beam.strength) }
            GradientStop { position: 0.8; color: Qt.alpha(beam.tint, 0) }
        }
        startX: light.from; startY: 0
        PathLine { x: light.from - light.lean; y: -light.rise }
        PathLine { x: light.end - light.lean; y: -light.rise }
        PathLine { x: light.end; y: 0 }
    }
}
