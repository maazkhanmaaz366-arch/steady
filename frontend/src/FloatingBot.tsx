import { motion, useReducedMotion } from 'framer-motion';

export type EmotionType = 'calm' | 'concern' | 'hope' | 'joy';

type FloatingBotProps = {
  emotion: EmotionType;
  isSpeaking?: boolean;
  mouthOpen?: number;
};

const EXPRESSIONS: Record<EmotionType, {
  glow: string;
  leftBrow: string;
  rightBrow: string;
  baseMouthY: number;
  curve: number;
  eyeScaleY: number;
}> = {
  calm: {
    glow: '#38bdf8', leftBrow: 'M 25 34 Q 34 31 43 34',
    rightBrow: 'M 57 34 Q 66 31 75 34', baseMouthY: 66, curve: 5, eyeScaleY: 1,
  },
  concern: {
    glow: '#f59e0b', leftBrow: 'M 25 37 Q 34 29 43 32',
    rightBrow: 'M 57 32 Q 66 29 75 37', baseMouthY: 69, curve: -4, eyeScaleY: .92,
  },
  hope: {
    glow: '#34d399', leftBrow: 'M 25 32 Q 34 27 43 32',
    rightBrow: 'M 57 32 Q 66 27 75 32', baseMouthY: 65, curve: 8, eyeScaleY: 1.05,
  },
  joy: {
    glow: '#a78bfa', leftBrow: 'M 25 29 Q 34 23 43 29',
    rightBrow: 'M 57 29 Q 66 23 75 29', baseMouthY: 63, curve: 14, eyeScaleY: .85,
  },
};

export function FloatingBot({ emotion, isSpeaking = false, mouthOpen = 0 }: FloatingBotProps) {
  const reduceMotion = useReducedMotion();
  const exp = EXPRESSIONS[emotion] ?? EXPRESSIONS.calm;
  const level = Math.max(0, Math.min(1, mouthOpen));
  const mouthY = exp.baseMouthY + exp.curve + (isSpeaking ? level * 12 : 0);
  const mouthPath = `M 37 ${exp.baseMouthY} Q 50 ${mouthY} 63 ${exp.baseMouthY}`;
  const auraAnimation = reduceMotion ? {} : {
    scale: isSpeaking ? [1, 1.25, 1] : [1, 1.08, 1],
    opacity: isSpeaking ? [.35, .58, .35] : [.2, .32, .2],
  };

  return <motion.div
    layoutId="steady-companion"
    transition={{ type: 'spring', stiffness: 260, damping: 24 }}
    className={`bot-companion bot-companion-${emotion}`}
    role="img"
    aria-label={`Steady companion with a ${emotion} expression${isSpeaking ? ', speaking' : ''}`}
  >
    <motion.div
      className="bot-aura"
      animate={auraAnimation}
      transition={{ duration: isSpeaking ? .55 : 3.2, repeat: reduceMotion ? 0 : Infinity, ease: 'easeInOut' }}
      style={{ backgroundColor: exp.glow }}
      aria-hidden="true"
    />
    <motion.svg
      viewBox="0 0 100 100"
      className="bot-face-art"
      aria-hidden="true"
      animate={reduceMotion ? undefined : { y: [0, -2.5, 0] }}
      transition={{ duration: 3.2, repeat: reduceMotion ? 0 : Infinity, ease: 'easeInOut' }}
    >
      <defs>
        <linearGradient id="steady-face-shell" x1="0" y1="0" x2="1" y2="1">
          <stop stopColor="#e0fff4"/><stop offset=".58" stopColor="#82d9d8"/><stop offset="1" stopColor="#5ba9d8"/>
        </linearGradient>
        <linearGradient id="steady-face-glass" x1="0" y1="0" x2="0" y2="1">
          <stop stopColor="#ddfff3"/><stop offset="1" stopColor="#9be3df"/>
        </linearGradient>
      </defs>
      <motion.path className="bot-antenna" d="M50 13V7" stroke="#328b9d" strokeWidth="3" strokeLinecap="round" animate={reduceMotion ? undefined : { rotate: [0, 5, 0] }} transition={{ duration: 3.8, repeat: reduceMotion ? 0 : Infinity, ease: 'easeInOut' }}/>
      <circle cx="50" cy="6" r="3.5" fill="#38ad8c" stroke="#effff7" strokeWidth="1.5"/>
      <circle cx="50" cy="52" r="43" fill="url(#steady-face-shell)" stroke={exp.glow} strokeWidth="3"/>
      <circle cx="50" cy="51" r="36" fill="url(#steady-face-glass)" stroke="#ecfff7" strokeWidth="1.5"/>
      <path d="M22 43Q25 24 45 19" fill="none" stroke="#fff" strokeOpacity=".65" strokeWidth="2.5" strokeLinecap="round"/>
      <motion.path d={exp.leftBrow} animate={{ d: exp.leftBrow }} transition={{ duration: .35 }} fill="none" stroke="#276176" strokeWidth="2.7" strokeLinecap="round"/>
      <motion.path d={exp.rightBrow} animate={{ d: exp.rightBrow }} transition={{ duration: .35 }} fill="none" stroke="#276176" strokeWidth="2.7" strokeLinecap="round"/>
      <motion.g
        className="bot-eye-dots"
        animate={reduceMotion ? { scaleY: exp.eyeScaleY } : { scaleY: [exp.eyeScaleY, exp.eyeScaleY, .1, exp.eyeScaleY] }}
        transition={reduceMotion ? { duration: .3 } : { duration: 5, repeat: Infinity, times: [0, .94, .97, 1] }}
        style={{ originY: '50%', transformBox: 'fill-box' }}
      >
        <circle cx="35" cy="47" r="4.2" fill="#173f59"/>
        <circle cx="65" cy="47" r="4.2" fill="#173f59"/>
        <circle cx="36.5" cy="45.5" r="1.15" fill="#fff"/>
        <circle cx="66.5" cy="45.5" r="1.15" fill="#fff"/>
      </motion.g>
      <motion.path
        d={mouthPath}
        animate={{ d: mouthPath }}
        transition={{ duration: .09, ease: 'easeOut' }}
        stroke={emotion === 'concern' ? '#5b7180' : '#248d86'}
        strokeWidth="3.2"
        strokeLinecap="round"
        fill="none"
      />
      {emotion === 'concern' && <><circle cx="26" cy="63" r="2.8" fill="#e98d9a" opacity=".32"/><circle cx="74" cy="63" r="2.8" fill="#e98d9a" opacity=".32"/></>}
    </motion.svg>
  </motion.div>;
}
