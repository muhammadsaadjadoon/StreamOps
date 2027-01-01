import { Link } from 'react-router-dom'
import { DETECTORS, WAY, WAYS, WAY_TEXT, type Detector } from '../api'
import { Key } from '../parts/charts'
import { Card } from '../parts/ui'

const WORDS: [string, string][] = [
  ['Batch', 'A few hundred rows that arrive together. All of them are predicted before the models see any of their answers.'], ['Decay', 'A model makes more mistakes than before, because the world has changed.'],
  ['The inputs move', 'The values of the columns change, but the rule stays. Often harmless.'], ['The rule changes', 'The same inputs lead to other answers. The old model becomes wrong, even if every column looks normal.'],
  ['Alarm level', 'How close the detector is to an alarm. 100% means that chance can no longer explain the mistakes.'], ['Late answers', 'In real life the truth arrives later. Until then nobody can count mistakes, only watch the inputs.'],
  ['Version', 'One trained model. A new version takes over only if it beats the old one on the newest rows.'], ['95% range', 'Where the result could be if other batches had come. If a range contains 0, the difference could be luck.'],
]
export default function Guide() {
  return (
    <>
      <div className="two"><Card title="Your first stream"><ol className="steps"><li><Link to="/new">Open a table</Link> or an example. The rows must have an order, such as a date.</li><li>Choose what to predict. The app trains four models on the first rows.</li><li>Press play at the bottom. At full speed a long stream takes about 20 seconds.</li><li>Click on a time in any chart. All pages then show that moment.</li><li>Open Four ways to see which care is worth it.</li></ol></Card>
        <Card title="Four ways to care for a model"><dl className="how">{WAYS.map((w) => <div key={w}><dt><Key way={w} /></dt><dd>{WAY_TEXT[w]}</dd></div>)}</dl></Card></div>
      <Card title="Five alarms"><dl className="words">{(Object.keys(DETECTORS) as Detector[]).map((d) => <div key={d}><dt>{DETECTORS[d][0]}</dt><dd>{DETECTORS[d][1]}</dd></div>)}<div><dt>Which one?</dt><dd>Start with ADWIN. The page <Link to="/detectors">Detector test</Link> shows how fast and how calm each one is.</dd></div></dl></Card>
      <Card title="Words"><dl className="words">{WORDS.map(([a, b]) => <div key={a}><dt>{a}</dt><dd>{b}</dd></div>)}</dl></Card>
      <Card title="Be careful"><ul className="ticks"><li>A high share of right answers can be empty. If 90% of the rows are “no”, always saying “no” is right in 90%. Compare with the most common answer.</li><li>“{WAY.watch}” can only be as good as its alarm. If the answers never arrive, choose the detector that watches the inputs.</li><li>Columns that are known only later give the answer away. Switch them off before you start.</li></ul></Card>
    </>
  )
}
