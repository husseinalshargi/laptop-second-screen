// A dotted laptop. It marks the place of one that is not there yet.
import QtQuick
import QtQuick.Shapes

Shape {
    id: outline
    property color color

    // Making it smaller must not move the hinge
    transformOrigin: Item.TopLeft
    preferredRendererType: Shape.CurveRenderer
    ShapePath {
        strokeColor: outline.color
        strokeWidth: 3
        strokeStyle: ShapePath.DashLine
        dashPattern: [0.3, 2.6]
        capStyle: ShapePath.RoundCap
        fillColor: "transparent"
        startX: -25; startY: -109
        PathLine { x: 0; y: 0 }
        PathLine { x: 112; y: 0 }
    }
}
