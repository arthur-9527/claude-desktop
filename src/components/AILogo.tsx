import React from 'react';

interface Props {
  size?: number;
}

export function AILogo({ size = 26 }: Props) {
  const innerSize = size / 2;
  return (
    <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} fill="none" xmlns="http://www.w3.org/2000/svg">
      <rect width={size} height={size} rx={size > 20 ? 8 : 6} fill="#26215C" />
      <svg x={innerSize / 2} y={innerSize / 2} width={innerSize} height={innerSize} viewBox="0 0 256 256" fill="none">
        <polygon points="148,32 88,140 124,140 108,224 176,108 136,108" fill="#A89EE8" />
      </svg>
    </svg>
  );
}
