import { useEffect, useState } from 'react';
import { AudioLines, Volume2 } from 'lucide-react';

export type VoiceController = {
  enabled: boolean;
  toggle: () => void;
};

export function useSteadyVoice(): VoiceController {
  const [enabled, setEnabled] = useState(() => {
    try { return localStorage.getItem('steady.voice.enabled') !== 'false'; }
    catch { return true; }
  });

  useEffect(() => {
    try { localStorage.setItem('steady.voice.enabled', String(enabled)); }
    catch { /* storage may be disabled */ }
  }, [enabled]);

  return { enabled, toggle: () => setEnabled(current => !current) };
}

export function VoiceControls({ voice }: { voice: VoiceController }) {
  return <div className="voice-controls">
    <button className="voice-toggle" onClick={voice.toggle} aria-pressed={voice.enabled} title={voice.enabled ? 'Turn Kokoro voice off' : 'Turn Kokoro voice on'}>
      {voice.enabled ? <Volume2/> : <AudioLines/>} Kokoro {voice.enabled ? 'on' : 'off'}
    </button>
    <details className="voice-settings">
      <summary aria-label="Voice settings" title="Voice settings">Voice</summary>
      <div className="voice-popover">
        <strong>Steady neural voice</strong>
        <small>Replies use Kokoro audio from the backend. Device and browser speech are not used.</small>
      </div>
    </details>
  </div>;
}
