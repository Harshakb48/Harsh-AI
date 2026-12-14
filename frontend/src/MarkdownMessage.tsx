import { useState } from "react";

function inline(content: string) {
  const tokens = content.split(/(`[^`]+`|\*\*[^*]+\*\*|\*[^*]+\*)/g);
  return tokens.map((token, index) => {
    if (token.startsWith("`") && token.endsWith("`")) return <code className="inline-code" key={index}>{token.slice(1, -1)}</code>;
    if (token.startsWith("**") && token.endsWith("**")) return <strong key={index}>{token.slice(2, -2)}</strong>;
    if (token.startsWith("*") && token.endsWith("*")) return <em key={index}>{token.slice(1, -1)}</em>;
    return token;
  });
}

function CodeBlock({ code, language }: { code: string; language: string }) {
  const [copied, setCopied] = useState(false);
  async function copyCode() {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      setCopied(false);
    }
  }

  const highlighted = code.split(/("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`|\/\/[^\n]*|#[^\n]*|\b(?:const|let|var|function|return|if|else|for|while|class|import|from|def|async|await|true|false|null|None|True|False)\b|\b\d+(?:\.\d+)?\b)/g);
  return <div className="code-block">
    <div className="code-toolbar"><span>{language || "code"}</span><button onClick={() => void copyCode()} type="button">{copied ? "Copied" : "Copy"}</button></div>
    <pre><code>{highlighted.map((part, index) => {
      const kind = /^(?:"|'|`)/.test(part) ? "string" : /^(?:\/\/|#)/.test(part) ? "comment" : /^\d/.test(part) ? "number" : /^(?:const|let|var|function|return|if|else|for|while|class|import|from|def|async|await|true|false|null|None|True|False)$/.test(part) ? "keyword" : "";
      return kind ? <span className={`syntax-${kind}`} key={index}>{part}</span> : part;
    })}</code></pre>
  </div>;
}

export default function MarkdownMessage({ content }: { content: string }) {
  const blocks = content.split(/```([^\n`]*)\n([\s\S]*?)```/g);
  return <div className="markdown-content">{blocks.map((part, index) => {
    if (index % 3 === 1) return <CodeBlock key={index} language={part.trim()} code={blocks[index + 1] ?? ""}/>;
    if (index % 3 === 2) return null;
    return part.split(/\n{2,}/).map((paragraph, paragraphIndex) => {
      const lines = paragraph.split("\n");
      const isList = lines.every((line) => /^\s*[-*]\s+/.test(line));
      if (isList) return <ul key={`${index}-${paragraphIndex}`}>{lines.map((line, lineIndex) => <li key={lineIndex}>{inline(line.replace(/^\s*[-*]\s+/, ""))}</li>)}</ul>;
      const heading = paragraph.match(/^(#{1,3})\s+(.+)$/);
      if (heading) {
        const Tag = `h${heading[1].length + 2}` as "h3" | "h4" | "h5";
        return <Tag key={`${index}-${paragraphIndex}`}>{inline(heading[2])}</Tag>;
      }
      return <p key={`${index}-${paragraphIndex}`}>{lines.map((line, lineIndex) => <span key={lineIndex}>{lineIndex > 0 && <br/>}{inline(line)}</span>)}</p>;
    });
  })}</div>;
}
