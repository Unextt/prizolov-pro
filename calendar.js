import { shift } from './core.js'
const escape = (s) =>
  s
    .replace(/\\/g, '\\\\')
    .replace(/\r\n?|\n/g, '\\n')
    .replace(/[;,]/g, '\\$&')
function fold(line) {
  let s = '',
    n = 0
  for (const c of line) {
    const k = new TextEncoder().encode(c).length
    if (n + k > 75) {
      s += '\r\n '
      n = 1
    }
    n += k
    s += c
  }
  return s
}
// Calendar days deliberately float. No invented appointment time or UTC conversion.
export function ics(events) {
  const stamp = new Date()
    .toISOString()
    .replace(/[-:]/g, '')
    .replace(/\.\d{3}/, '')
  const day = (d) => d.replaceAll('-', '')
  const lines = [
    'BEGIN:VCALENDAR',
    'VERSION:2.0',
    'PRODID:-//Prizolov PRO//RU',
    'CALSCALE:GREGORIAN',
  ]
  for (const e of events) {
    lines.push(
      'BEGIN:VEVENT',
      'UID:' + e.a.id + '-' + encodeURIComponent(e.key) + '@prizolov.local',
      'DTSTAMP:' + stamp,
      'DTSTART;VALUE=DATE:' + day(e.when),
      'DTEND;VALUE=DATE:' + day(shift(e.when, 1)),
      'SUMMARY:' +
        escape([e.title, e.a.title, e.stage].filter(Boolean).join(' · ')),
      'DESCRIPTION:' +
        escape(
          'Часовой пояс акции — ' +
            e.a.zone +
            '. Дата по условиям — ' +
            e.day +
            '. Проверьте точное время у организатора.',
        ),
      'TRANSP:TRANSPARENT',
      'END:VEVENT',
    )
  }
  return [...lines, 'END:VCALENDAR', ''].map(fold).join('\r\n')
}
