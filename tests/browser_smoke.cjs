async page => {
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  const root = 'PROOFMARGIN_SMOKE_FIXTURES';
  await page.locator('#file').setInputFiles(root + '/calibration-a.pdf');
  await page.getByRole('heading', {name: 'calibration-a.pdf'}).waitFor();
  await page.getByRole('button', {name: /Table.*Results by split/}).click();
  await page.getByText('按行列定位', {exact: true}).click();
  await page.getByLabel('行名').fill('Validation');
  await page.getByLabel('列名').fill('Ours');
  await page.getByRole('button', {name: '定位数值'}).click();
  await page.getByText('Validation × Ours = 8.0', {exact: true}).waitFor();
  await page.locator('#page-image').waitFor({state: 'visible'});
  if (await page.locator('#page').textContent() !== '2 / 2') throw new Error('Table source opened on the wrong page.');
  await page.reload();
  await page.locator('#table-evidence').getByRole('button', {name: '8.0', exact: true}).waitFor();
  if (await page.locator('#page').textContent() !== '2 / 2') throw new Error('The source link did not survive reload.');

  await page.getByText('LaTeX 源码', {exact: true}).click();
  await page.locator('#latex-file').setInputFiles(root + '/calibration.tex');
  await page.getByRole('button', {name: /Equation.*calibration/}).click();
  await page.locator('#formula math').waitFor();
  if (!(await page.locator('#location').textContent()).includes('calibration.tex')) {
    throw new Error('The equation lost its source-file reference.');
  }

  async function attachComparison(value, split) {
    await page.getByRole('button', {name: '添加当前论文'}).click();
    const form = page.locator('#record');
    await form.locator('[name=kind]').selectOption('comparison');
    await form.locator('[name=label]').fill('Error rate');
    await form.locator('[name=value]').fill(value);
    await form.locator('[name=attach]').check();
    await form.locator('[name=mode]').selectOption('experiment');
    for (const [key, setting] of Object.entries({dataset: 'Calibration', split, metric: 'error', unit: '%', protocol: 'A'})) {
      await form.locator('[name=' + key + ']').fill(setting);
    }
    await form.getByRole('button', {name: '保存条目'}).click();
    await page.locator('#matrix').getByText(value, {exact: true}).waitFor();
  }
  await page.getByRole('button', {name: /Experiment.*3 Results/}).click();
  await page.getByRole('button', {name: '研究空间'}).click();
  await page.locator('#create-project input').fill('Calibration');
  await page.locator('#create-project button').click();
  await attachComparison('8%', 'validation');
  await page.locator('#close-projects').click();
  await page.locator('#file').setInputFiles(root + '/calibration-b.pdf');
  await page.getByRole('heading', {name: 'calibration-b.pdf'}).waitFor();
  await page.getByRole('button', {name: /Experiment.*3 Results/}).click();
  await page.getByRole('button', {name: '研究空间'}).click();
  await attachComparison('7%', 'test');
  await page.locator('#matrix').getByText('实验设置不同，不能直接比较').waitFor();
  await page.locator('#matrix').getByText('8%', {exact: true}).locator('..').getByRole('button').click();
  await page.getByRole('heading', {name: 'calibration-a.pdf'}).waitFor();
  if (!(await page.locator('#excerpt').textContent()).includes('10 to 8')) throw new Error('The comparison led to the wrong source.');
  if (errors.length) throw new Error(errors.join('\n'));
}
