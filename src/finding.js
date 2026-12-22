function finding(f) {
  const box = node('article');
  box.dataset.kind = f.kind;
  box.append(node('b', f.kind), node('h2', f.subject), node('p', f.evidence));
  if (f.source) box.append(node('code', 'Possible source · ' + f.source));
  box.append(node('p', f.action));
  if (f.metrics?.examples?.length)
    box.append(node('small', 'Examples · ' + f.metrics.examples.join(' · ')));
  return box;
}
