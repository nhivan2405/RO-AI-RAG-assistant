const commands: Record<string, string> = {
  times: ' × ',
  cdot: ' × ',
  div: ' / ',
  pm: ' ± ',
  leq: ' ≤ ',
  le: ' ≤ ',
  geq: ' ≥ ',
  ge: ' ≥ ',
  neq: ' ≠ ',
  approx: ' ≈ ',
  infty: '∞',
  alpha: 'α',
  beta: 'β',
  gamma: 'γ',
  delta: 'δ',
  pi: 'π',
  theta: 'θ',
};

interface BracedExpression {
  body: string;
  end: number;
}

function braced(value: string, start: number): BracedExpression | null {
  if (value[start] !== '{') return null;
  let depth = 0;
  for (let index = start; index < value.length; index += 1) {
    if (value[index] === '{') depth += 1;
    if (value[index] === '}') depth -= 1;
    if (depth === 0) {
      return { body: value.slice(start + 1, index), end: index + 1 };
    }
  }
  return null;
}

function renderExpression(value: string): string | null {
  let result = '';
  for (let index = 0; index < value.length;) {
    if (value.startsWith('\\frac', index)) {
      const numerator = braced(value, index + 5);
      const denominator = numerator && braced(value, numerator.end);
      if (!numerator || !denominator) return null;
      const top = renderExpression(numerator.body);
      const bottom = renderExpression(denominator.body);
      if (top === null || bottom === null) return null;
      result += `(${top}) / (${bottom})`;
      index = denominator.end;
      continue;
    }
    if (value.startsWith('\\sqrt', index)) {
      const radicand = braced(value, index + 5);
      if (!radicand) return null;
      const inner = renderExpression(radicand.body);
      if (inner === null) return null;
      result += `√(${inner})`;
      index = radicand.end;
      continue;
    }
    if (value[index] === '\\') {
      const command = /^\\([a-zA-Z]+|[%{}])/u.exec(value.slice(index));
      if (!command) return null;
      const name = command[1];
      if (name === 'left' || name === 'right') {
        index += command[0].length;
        continue;
      }
      if (name === 'text' || name === 'mathrm' || name === 'operatorname') {
        const argument = braced(value, index + command[0].length);
        if (!argument) return null;
        result += argument.body;
        index = argument.end;
        continue;
      }
      const replacement =
        name === '%'
          ? '%'
          : name === '{'
            ? '{'
            : name === '}'
              ? '}'
              : commands[name];
      if (replacement === undefined) return null;
      result += replacement;
      index += command[0].length;
      continue;
    }
    if (value[index] === '^' || value[index] === '_') {
      const operator = value[index];
      const group = braced(value, index + 1);
      if (group) {
        const inner = renderExpression(group.body);
        if (inner === null) return null;
        result += `${operator}(${inner})`;
        index = group.end;
        continue;
      }
    }
    result += value[index] === '{' || value[index] === '}' ? '' : value[index];
    index += 1;
  }
  return result;
}

function convert(original: string, expression: string, block: boolean): string {
  const rendered = renderExpression(expression.trim());
  if (rendered === null) return `\`${original}\``;
  return block ? `\n\n${rendered.trim()}\n\n` : rendered;
}

function hasMathSignal(expression: string): boolean {
  return /\\[a-zA-Z]+|[=^_*+<>\/-]|\s\/\s/u.test(expression);
}

function renderOutsideCode(value: string): string {
  let result = '';
  for (let index = 0; index < value.length;) {
    const opener = value.startsWith('$$', index)
      ? '$$'
      : value.startsWith('\\[', index)
        ? '\\['
        : value.startsWith('\\(', index)
          ? '\\('
          : value[index] === '$'
            ? '$'
            : '';
    if (!opener) {
      result += value[index];
      index += 1;
      continue;
    }
    const closer = opener === '\\[' ? '\\]' : opener === '\\(' ? '\\)' : opener;
    const end = value.indexOf(closer, index + opener.length);
    if (end < 0) {
      result += opener;
      index += opener.length;
      continue;
    }
    const expression = value.slice(index + opener.length, end);
    const original = value.slice(index, end + closer.length);
    const block = opener === '$$' || opener === '\\[';
    if (opener === '$' && /^\d/u.test(expression) && !hasMathSignal(expression)) {
      result += opener;
      index += opener.length;
      continue;
    }
    if (!block && !hasMathSignal(expression)) {
      result += original;
      index = end + closer.length;
      continue;
    }
    result += convert(original, expression, block);
    index = end + closer.length;
  }
  return result;
}

export function readableMath(content: string): string {
  return content
    .split(/(```[\s\S]*?```|`[^`\n]*`)/g)
    .map((part, index) =>
      index % 2 ? part : renderOutsideCode(part),
    )
    .join('');
}
