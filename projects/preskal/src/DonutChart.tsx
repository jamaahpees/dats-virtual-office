export interface DonutChartSegment {
  label: string;
  value: number;
  color: string;
}

export interface DonutChartProps {
  segments: DonutChartSegment[];
  size?: number;
  innerRadius?: number;
  title?: string;
}

function polarToCartesian(
  centerX: number,
  centerY: number,
  radius: number,
  angleInDegrees: number
): { x: number; y: number } {
  const angleInRadians = ((angleInDegrees - 90) * Math.PI) / 180.0;
  return {
    x: centerX + radius * Math.cos(angleInRadians),
    y: centerY + radius * Math.sin(angleInRadians),
  };
}

function describeArc(
  x: number,
  y: number,
  radius: number,
  startAngle: number,
  endAngle: number
): string {
  const start = polarToCartesian(x, y, radius, endAngle);
  const end = polarToCartesian(x, y, radius, startAngle);
  const largeArcFlag = endAngle - startAngle <= 180 ? '0' : '1';
  return ['M', start.x, start.y, 'A', radius, radius, 0, largeArcFlag, 0, end.x, end.y].join(' ');
}

export function DonutChart(props: DonutChartProps) {
  const size = props.size ?? 200;
  const innerRadius = props.innerRadius ?? 0.5;
  const centerX = size / 2;
  const centerY = size / 2;
  const radius = size / 2 - 10;
  const innerR = radius * innerRadius;

  const total = props.segments.reduce((sum, seg) => sum + seg.value, 0);

  if (total === 0) {
    return (
      <div className="donut-chart-empty" style={{ width: size, height: size }}>
        <p>Tidak ada data</p>
      </div>
    );
  }

  let currentAngle = 0;
  const paths: JSX.Element[] = [];

  props.segments.forEach((segment, index) => {
    const percentage = (segment.value / total) * 100;
    const angle = (segment.value / total) * 360;
    const startAngle = currentAngle;
    const endAngle = currentAngle + angle;

    if (angle > 0) {
      const outerArc = describeArc(centerX, centerY, radius, startAngle, endAngle);
      const innerArc = describeArc(centerX, centerY, innerR, endAngle, startAngle);

      const pathData = `${outerArc} L ${polarToCartesian(centerX, centerY, innerR, endAngle).x} ${
        polarToCartesian(centerX, centerY, innerR, endAngle).y
      } ${innerArc} Z`;

      paths.push(
        <path
          key={index}
          d={pathData}
          fill={segment.color}
          stroke="#fff"
          strokeWidth="2"
          className="donut-segment"
        >
          <title>{`${segment.label}: ${segment.value} (${percentage.toFixed(1)}%)`}</title>
        </path>
      );
    }

    currentAngle = endAngle;
  });

  return (
    <div className="donut-chart-container">
      {props.title ? <h3 className="donut-chart-title">{props.title}</h3> : null}
      <div className="donut-chart-wrapper">
        <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} className="donut-chart-svg">
          {paths}
        </svg>
        <div className="donut-chart-legend">
          {props.segments.map((segment, index) => {
            const percentage = ((segment.value / total) * 100).toFixed(1);
            return (
              <div key={index} className="donut-legend-item">
                <span className="donut-legend-color" style={{ backgroundColor: segment.color }} />
                <span className="donut-legend-label">{segment.label}</span>
                <span className="donut-legend-value">
                  {segment.value} ({percentage}%)
                </span>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
