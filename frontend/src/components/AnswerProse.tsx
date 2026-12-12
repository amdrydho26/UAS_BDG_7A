import { parseMarkdown } from '../lib/markdown'

interface AnswerProseProps {
  markdown: string
}

export default function AnswerProse({ markdown }: AnswerProseProps) {
  return (
    <div
      className="prose"
      dangerouslySetInnerHTML={{ __html: parseMarkdown(markdown || '') }}
    />
  )
}
