
import React, { useEffect, useState } from "react"
import { Layer, Stage, Image, Rect } from 'react-konva';
import Point from './Point'
import Konva from 'konva';

export interface PointCanvasProps {
  pointsInfo: any[],
  mode: string,
  selectedId: string | null,
  setSelectedId: any,
  setPointsInfo: any,
  setLabel: any,
  color_map: any,
  scale: number,
  label: string,
  image_size: number[],
  image: any,
  strokeWidth: number
  zoom: number
}

const PointCanvas = (props: PointCanvasProps) => {
  const {
    pointsInfo,
    mode,
    selectedId,
    setSelectedId,
    setPointsInfo,
    setLabel,
    color_map,
    scale,
    label,
    image_size,
    image,
    strokeWidth,
    zoom
  }: PointCanvasProps = props

  // Factor para convertir entre coordenadas de imagen y coordenadas de pantalla.
  const factor = scale * zoom

  // Modos de modificación masiva por zona (arrastrar para seleccionar un área).
  const isAreaMode = mode === 'AreaDel' || mode === 'AreaLabel'

  // Punto inicial del arrastre (en coordenadas de imagen) y rectángulo en curso.
  const [selStart, setSelStart] = useState<{ x: number, y: number } | null>(null)
  const [selRect, setSelRect] = useState<{ x: number, y: number, width: number, height: number } | null>(null)

  const checkDeselect = (e: any) => {
    if (!(e.target instanceof Konva.Circle)) {
      if (selectedId === null && mode === 'Transform') {
        const pointer = e.target.getStage().getPointerPosition()
        const points = pointsInfo.slice();
        const new_id = Date.now().toString()
        points.push({
          x: pointer.x / factor,
          y: pointer.y / factor,
          label: label,
          stroke: color_map[label],
          id: new_id
        })
        setPointsInfo(points);
        setSelectedId(new_id);
      } else {
        setSelectedId(null);
      }
    }
  };

  const getPointerImageCoords = (e: any) => {
    const pointer = e.target.getStage().getPointerPosition()
    return { x: pointer.x / factor, y: pointer.y / factor }
  }

  const handleMouseDown = (e: any) => {
    if (isAreaMode) {
      const { x, y } = getPointerImageCoords(e)
      setSelStart({ x, y })
      setSelRect({ x, y, width: 0, height: 0 })
      return
    }
    checkDeselect(e)
  }

  const handleMouseMove = (e: any) => {
    if (!isAreaMode || selStart === null) return
    const { x, y } = getPointerImageCoords(e)
    setSelRect({
      x: Math.min(selStart.x, x),
      y: Math.min(selStart.y, y),
      width: Math.abs(x - selStart.x),
      height: Math.abs(y - selStart.y)
    })
  }

  const handleMouseUp = (e: any) => {
    if (!isAreaMode || selRect === null) {
      setSelStart(null)
      setSelRect(null)
      return
    }

    const { x, y, width, height } = selRect

    // Solo aplicamos la acción si el área tiene tamaño real (evita clics sueltos).
    if (width > 1 && height > 1) {
      const isInside = (p: any) =>
        p.x >= x && p.x <= x + width && p.y >= y && p.y <= y + height

      const points = pointsInfo.slice()
      if (mode === 'AreaDel') {
        setPointsInfo(points.filter((p: any) => !isInside(p)))
      } else if (mode === 'AreaLabel') {
        setPointsInfo(points.map((p: any) =>
          isInside(p) ? { ...p, label: label, stroke: color_map[label] } : p
        ))
      }
    }

    setSelStart(null)
    setSelRect(null)
  }

  useEffect(() => {
    const points = pointsInfo.slice();
    for (let i = 0; i < points.length; i++) {
      if (points[i].x < 0 || points[i].y < 0) {
        points[i].x = Math.max(0, points[i].x)
        points[i].y = Math.max(0, points[i].y)
        setPointsInfo(points)
      }
      if (points[i].x > image_size[0] || points[i].y > image_size[1]) {
        points[i].x = Math.min(points[i].x, image_size[0])
        points[i].y = Math.min(points[i].y, image_size[1])
        setPointsInfo(points)
      }
    }
  }, [pointsInfo, image_size])

  return (
    <div>
      <Stage
        width={image_size[0] * factor}
        height={image_size[1] * factor}
        onMouseDown={handleMouseDown}
        onMouseMove={handleMouseMove}
        onMouseUp={handleMouseUp}
      >
        <Layer>
          <Image image={image} scaleX={factor} scaleY={factor} />
        </Layer>
        <Layer>
          {pointsInfo.map((point, i) => {
            return (
              <Point
                key={i}
                rectProps={point}
                scale={factor}
                strokeWidth={strokeWidth}
                isSelected={mode === 'Transform' && point.id === selectedId}
                onClick={() => {
                  if (mode === 'Transform') {
                    setSelectedId(point.id);
                    const points = pointsInfo.slice();
                    const lastIndex = points.length - 1;
                    const lastItem = points[lastIndex];
                    points[lastIndex] = points[i];
                    points[i] = lastItem;
                    setPointsInfo(points);
                    setLabel(point.label)
                  } else if (mode === 'Del') {
                    const points = pointsInfo.slice();
                    setPointsInfo(points.filter((element) => element.id !== point.id));
                  }
                }}
                onChange={(newAttrs: any) => {
                  const points = pointsInfo.slice();
                  points[i] = newAttrs;
                  setPointsInfo(points);
                }}
              />
            );
          })}
        </Layer>
        {selRect !== null && (
          <Layer listening={false}>
            <Rect
              x={selRect.x * factor}
              y={selRect.y * factor}
              width={selRect.width * factor}
              height={selRect.height * factor}
              fill={mode === 'AreaDel' ? 'rgba(255,0,0,0.15)' : 'rgba(0,160,255,0.15)'}
              stroke={mode === 'AreaDel' ? 'rgba(255,0,0,0.9)' : 'rgba(0,160,255,0.9)'}
              strokeWidth={1}
              dash={[6, 4]}
            />
          </Layer>
        )}
      </Stage>
    </div>
  );
};

export default PointCanvas;
