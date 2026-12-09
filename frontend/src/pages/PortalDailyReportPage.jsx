import DailyMetricDetails from "../components/Orders/DailyMetricDetails";
import { dailyMetricDetails } from "../utils/dailyMetricDetails";
import { dailyApplicationSummary } from "../utils/dailyApplicationSummary";
import reportLogo from '../assets/icons/logo-vst.svg';
import { useEffect, useRef, useState } from 'react';
import axios from '../api/axios';
import { useDealerContext } from '../hooks/useDealerContext';
import './DealerReconciliationPage.css';
import './PortalDailyReportPage.css';

const zone = 'Europe/Kiev';
const dayFormat = new Intl.DateTimeFormat('sv-SE', { timeZone: zone });
const timeFormat = new Intl.DateTimeFormat('uk-UA', { timeZone: zone, dateStyle: 'long', timeStyle: 'medium' });
const clockFormat = new Intl.DateTimeFormat("uk-UA", { timeZone: zone, hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23" });

const orderStatusLabels = {
  'Подтверждено': 'Підтверджені',
  'Ждем подтверждения': 'Очікують підтвердження',
  'Ждем оплати': 'Очікують оплату',
  'Ждем оплаты': 'Очікують оплату',
};

export default function PortalDailyReportPage() {
  const { isLoading, isSuperAdmin } = useDealerContext();
  const today = dayFormat.format(new Date());
  const [dates, setDates] = useState(() => ({ from: today, to: today }));
  const [period, setPeriod] = useState(dates);
  const [loadingReport, setLoadingReport] = useState(true);

  const [report, setReport] = useState(null);
  const [error, setError] = useState('');
  const [downloading, setDownloading] = useState(false);
  const [downloadError, setDownloadError] = useState('');
  const reportElement = useRef(null);
  const [detail, setDetail] = useState(null);
  const dialog = useRef(null);
  useEffect(() => { if (detail) dialog.current?.showModal(); }, [detail]);
  useEffect(() => {
    if (!isSuperAdmin) return;
    const controller = new AbortController();
    setLoadingReport(true);
    setReport(null);
    setDetail(null);
    setError('');
    setDownloadError('');
    axios.get('/dealer-reconciliation/', {
      params: { date_from: period.from, date_to: period.to, daily: 1 },
      signal: controller.signal,
      timeout: 180000,
    }).then(({ data }) => {
      if (!controller.signal.aborted) setReport(data);
    }).catch(err => {
      if (!controller.signal.aborted) setError(err.response?.data?.detail || 'Не вдалося сформувати денний звіт.');
    }).finally(() => {
      if (!controller.signal.aborted) setLoadingReport(false);
    });
    return () => controller.abort();
  }, [isSuperAdmin, period]);

  if (isLoading) return <p>Завантаження…</p>;
  if (!isSuperAdmin) return <p role="alert">Звіт доступний лише адміністратору.</p>;

  const totals = report?.totals;

  const submissions = dailyApplicationSummary(report?.rows || []);
  const applications = submissions.applications;
  const formedOrders = submissions.formedOrders;
  const newApplications = submissions.groups[0];
  const processingApplications = submissions.groups[1];
  const orderTimes = new Map();
  for (const app of applications) {
    for (const [guid, minutes] of Object.entries(app.orderProcessingMinutes ?? {})) {
      orderTimes.set(guid, Math.min(orderTimes.get(guid) ?? minutes, minutes));
    }
  }
  const averageOrderTime = orderTimes.size
    ? Math.round([...orderTimes.values()].reduce((sum, minutes) => sum + minutes, 0) / orderTimes.size)
    : null;
  const averageOrderLabel = 'Середній час до оформлення замовлення';

  const mismatches = applications.filter(app => app.orders.length > 0 && app.constructions !== app.orderConstructions);


  const overnightLabel = "Подані вчора — оформлені сьогодні";
  const overnight = report?.overnightApplications ?? [];
  const pendingLabel = 'З учора без замовлень';
  const refusedLabel = 'Автовідхилено за період';
  const movement = report?.dailyMovements;
  const detailModel = detail && (detail.metricKey || (detail.kind === "orders" && !detail.rows)) ? dailyMetricDetails(detail, submissions, orderTimes) : null;
  const showPostingCoverage = ["unposted", "deleted"].includes(detail?.postingGroup);
  const postingLabels = {
    unposted: "Усі непроведені",
    deleted: "Усі позначені на видалення",
    mixed: "Непроведені та позначені на видалення",
    partial: "Частково проведені",
  };
  const postingGroups = Object.keys(postingLabels).map(key => ({ key, rows: [] }));
  const postingState = order => order.markedForDeletion ? "deleted" : order.posted ? "posted" : "unposted";
  for (const app of applications) {
    const states = new Set(app.orders.map(postingState));
    if (!states.size || (states.size === 1 && states.has("posted"))) continue;
    const key = states.has("posted") ? "partial" : states.size > 1 ? "mixed" : states.values().next().value;
    postingGroups.find(group => group.key === key).rows.push(app);
  }
  const matches = detail?.rows ?? (detailModel ? detailModel.rows : detail ? (detail.kind === "orders" ? formedOrders.filter(order => detail.statusGuid === undefined || String(order.stateGuid || "").toUpperCase() === detail.statusGuid) : detail.label === overnightLabel ? overnight : detail.label === pendingLabel ? report.previousDayPendingApplications ?? [] : detail.label === refusedLabel ? report.autoRefusedOrders ?? [] : applications.filter(detail.filter)) : []);

  const newApplicationConstructions = applications.reduce((sum, app) => sum + (app.orders.length === 0 ? app.constructions : 0), 0);

  async function downloadPdf() {
    setDownloading(true);
    setDownloadError('');
    try {
      const { default: html2pdf } = await import('html2pdf.js');
      const copy = reportElement.current.cloneNode(true);
      copy.classList.add('daily-pdf-export');
      copy.querySelector('dialog')?.remove();

      await html2pdf().set({
        margin: 12,
        filename: 'Портал-за-день-' + [...new Set([report.period.from, report.period.to])].join('_') + '.pdf',
        jsPDF: { unit: 'mm', format: 'a4' },
        html2canvas: { scale: 2, backgroundColor: '#fff' },
        pagebreak: { avoid: ['.daily-print-flow', '.daily-print-chart'] },
      }).from(copy).save();
    } catch {
      setDownloadError('Не вдалося завантажити PDF.');
    } finally {
      setDownloading(false);
    }
  }

  return (
    <main ref={reportElement} className="reconcile-page portal-daily-report">
      <img className="daily-pdf-logo" src={reportLogo} alt="Вікна Стиль" />
      <span className="reconcile-eyebrow">Звіти · Новий портал</span>
      <h1>Портал за день</h1>
      <form className="daily-report-filters portal-daily-print" onSubmit={event => {
        event.preventDefault();
        setPeriod({ ...dates });
      }}>
        <label>З<input type="date" required max={dates.to || today} value={dates.from} onChange={event => setDates({ ...dates, from: event.target.value })} /></label>
        <label>По<input type="date" required min={dates.from} max={today} value={dates.to} onChange={event => setDates({ ...dates, to: event.target.value })} /></label>
        <button type="submit" disabled={loadingReport || downloading}>Сформувати звіт</button>
      </form>
      {report && <div className="daily-report-actions portal-daily-print"><button type="button" onClick={() => window.print()}>Друк</button> <button type="button" onClick={downloadPdf} disabled={downloading}>{downloading ? "Готуємо PDF…" : "Завантажити PDF"}</button></div>}
      {downloadError && <p className="portal-daily-print" role="alert">{downloadError}</p>}
      {error && <p role="alert">{error}</p>}
      {!error && !report && <p role="status">Формуємо денний звіт…</p>}
      {report && <>
        <p><strong>Період</strong> {report.period.from.split("-").reverse().join(".")} 00:00:00 — {report.period.to.split("-").reverse().join(".")} {report.period.to === dayFormat.format(new Date(report.generatedAt)) ? clockFormat.format(new Date(report.generatedAt)) : "23:59:59"} · за Києвом</p>
        <p>Станом на {timeFormat.format(new Date(report.generatedAt))}</p>
        <section className="reconcile-panel">
          <h2>Основні показники</h2>
          <dl className="reconcile-application-metrics">
            {[
              ['Кількість дилерів, які подали заявки', submissions.total.dealers, () => true, 'dealers'],
              ['Кількість заявок, поданих дилерами', submissions.total.applications, () => true, 'applications'],
              ['Кількість конструкцій у заявках', totals.applicationConstructions, app => app.constructions > 0, 'appConstructions'],
              ['К-сть неоформлених заявок', newApplications.applications, app => newApplications.guids.has(app.guid), 'unformed'],
              ['Кількість заявок зі статусом «Замірник»', submissions.groups.find(group => group.key === "measurement").applications,
                app => submissions.groups.find(group => group.key === "measurement").guids.has(app.guid), 'measurement'],
              ['Кількість заявок в обробці', processingApplications.applications, app => processingApplications.guids.has(app.guid), 'processing'],
              [averageOrderLabel, averageOrderTime === null ? '—' : averageOrderTime + ' хв', () => true, 'average'],
              ['Кількість оформлених замовлень', formedOrders.length, () => true, 'orders'],
              ['Кількість конструкцій у замовленнях', totals.linkedConstructions, () => true, 'orderConstructions'],
              ['Кількість підтверджених замовлень', totals.confirmedLinkedOrders, () => true, 'confirmedOrders'],
              ['Кількість конструкцій у підтверджених замовленнях', totals.confirmedLinkedConstructions, () => true, 'confirmedConstructions'],
            ].map(([label, value, filter = () => true, metricKey]) => (
              <div key={label} className={metricKey === "measurement" || label === averageOrderLabel || label === overnightLabel || label === "Кількість дилерів, які подали заявки" ? undefined : "daily-screen-metric"}>
                <dt>{label}</dt><dd><button type="button" className="daily-metric" aria-expanded={detail?.label === label} aria-controls={detail?.label === label ? 'daily-metric-details' : undefined} onClick={() => setDetail(current => current?.label === label ? null : { label, filter, metricKey })} aria-label={label + " · " + value}>{value}</button></dd>
              </div>
            ))}
          </dl>
        </section>
        <section className="reconcile-panel daily-screen-status">
          <h2>Заявки з непроведеними або позначеними на видалення замовленнями</h2>
          <table>
            <thead><tr><th>Стан замовлень у заявці</th><th>Заявок</th></tr></thead>
            <tbody>{postingGroups.map(group => <tr key={group.key}>
              <th scope="row">{postingLabels[group.key]}</th>
              <td><button type="button" className="daily-metric" onClick={() => setDetail({ label: postingLabels[group.key], rows: group.rows, showApplicationComment: true, showOrderStates: true, showOrderComments: true })}>{group.rows.length}</button></td>
            </tr>)}</tbody>
          </table>
        </section>
        {detail && <dialog ref={dialog} id="daily-metric-details" className="reconcile-dialog daily-metric-details" aria-labelledby="daily-detail-title" onClose={() => setDetail(null)}><button className="reconcile-close" type="button" onClick={() => dialog.current.close()}>Закрити</button>
          <h2 id="daily-detail-title">{detailModel ? detailModel.title : <>{detail.label} · {detail.kind === 'orders' ? matches.length : detail.label === 'Кількість оформлених замовлень' ? formedOrders.length : matches.length} {detail.kind === 'orders' || detail.label === refusedLabel || detail.label === 'Кількість оформлених замовлень' ? 'замовлень' : 'заявок'}</>}</h2>
          {detailModel ? <DailyMetricDetails model={detailModel} /> : detail.kind === "orders" ? <div className="reconcile-scroll"><table>
            <thead><tr><th>Дилер</th><th>№ замовлення</th><th>Дата замовлення</th><th>Статус</th>{detail.rows && <><th>Хто встановив статус</th><th>Коментар з 1С</th></>}<th>Конструкцій</th><th>Заявки</th>{detail.showApplicationComment && <th>Коментар до заявки</th>}<th>Менеджер</th></tr></thead>
            <tbody>{matches.map(order => <tr key={order.guid}>
              <td>{order.dealer}</td><td>{order.number}</td><td>{order.date}</td>
              <td>{orderStatusLabels[order.state] ?? order.state}{!order.posted && !order.markedForDeletion && order.hasServiceNoteComment && <><br /><small>Службова в коментарі</small></>}</td>{detail.rows && <><td>{order.lastStatusManager || "—"}</td><td style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{order.orderComment || "—"}</td></>}<td>{order.constructions}</td>
              <td>{order.applications.map(app => app.number).join(", ") || "—"}</td>{detail.showApplicationComment && <td>{order.applications.filter(app => app.comment).map(app => <div key={app.guid} style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{app.number} · {app.comment}</div>)}</td>}<td>{order.manager || "—"}</td>
            </tr>)}</tbody>
          </table></div> : detail.label === refusedLabel ? <div className="reconcile-scroll"><table>
            <thead><tr><th>Дилер</th><th>Замовлення</th><th>Конструкцій</th><th>Заявки</th><th>Дата відхилення</th><th>Менеджер</th><th>Причина</th></tr></thead>
            <tbody>{matches.map(order => <tr key={order.guid}><td>{order.dealer}</td><td>{order.number}</td><td>{order.constructions}</td><td>{order.applications.map(app => app.number + ' · ' + app.date.slice(0, 10)).join(', ')}</td><td>{order.events.map(event => event.date).join(', ')}</td><td>{[...new Set(order.events.map(event => event.manager || '—'))].join(', ')}</td><td>{[...new Set(order.events.map(event => event.reason))].join('; ')}</td></tr>)}</tbody>
          </table></div> : <div className="reconcile-scroll">
            <table>
              <thead><tr><th>Дилер</th><th>№ заявки / дата подання</th>{detail.rows && <th>Статус заявки в 1С</th>}{detail.showApplicationComment && <th>Коментар до заявки</th>}<th>Конструкцій у заявці</th><th>Пов’язані замовлення</th>{detail.showOrderComments && <th>Коментарі до замовлень з 1С</th>}{showPostingCoverage && <th>Замовлень у цьому стані</th>}<th>Менеджер</th><th>{detail.label === averageOrderLabel ? "Час оформлення за замовленнями" : "Час до останнього замовлення"}</th></tr></thead>
              <tbody>{matches.map(app => <tr key={app.guid}>
                <td>{app.dealer}</td><td>{app.number}<br />{app.date}</td>{detail.rows && <td>{app.state || "—"}</td>}{detail.showApplicationComment && <td style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{app.applicationComment}</td>}<td>{app.constructions}</td>
                <td>{detail.showOrderStates ? app.orders.map(order => <div key={order.guid} style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{order.number} · {{posted:"Проведено", unposted:"Непроведено", deleted:"Позначено на видалення"}[postingState(order)]} · {orderStatusLabels[order.state] ?? order.state}{!detail.showOrderComments && order.orderComment && <><br />{order.orderComment}</>}</div>) : app.orders.map(order => order.number + (order.createdAt ? ' · ' + order.createdAt : '')).join(', ') || '—'}</td>
                {detail.showOrderComments && <td style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
                  {app.orders.filter(order => postingState(order) !== "posted" && order.orderComment)
                    .map(order => <div key={order.guid}>{order.number} · {order.orderComment}</div>)}
                </td>}
                {showPostingCoverage && (() => {
                  const total = app.orders.length;
                  const matching = app.orders.filter(order => detail.postingGroup === "deleted"
                    ? order.markedForDeletion
                    : !order.markedForDeletion && !order.posted).length;
                  return <td>{matching === total ? "Усі" : "Частина"} · {matching} з {total}</td>;
                })()}
                <td>{[...new Set(app.orders.map(order => order.manager).filter(Boolean))].join(', ') || '—'}</td>
                <td>{detail.label === averageOrderLabel ? app.orders.filter(order => Number.isFinite(app.orderProcessingMinutes?.[order.guid]) && orderTimes.get(order.guid) === app.orderProcessingMinutes[order.guid]).map(order => order.number + ' · ' + Math.round(app.orderProcessingMinutes[order.guid]) + ' хв').join(', ') : Number.isFinite(app.processingMinutes) ? Math.round(app.processingMinutes) + ' хв' : '—'}</td>
              </tr>)}</tbody>
            </table>
          </div>}
          {!matches.length && <p>Документів за цим показником немає.</p>}
        </dialog>}
        <section className="reconcile-panel daily-screen-status">
          <h2>Оформлені замовлення за статусами</h2>
          <table>
            <thead><tr><th scope="col">Статус</th><th scope="col">Замовлень</th><th scope="col">Конструкцій</th></tr></thead>
            <tbody>{submissions.formedOrderStatuses.map(row => <tr key={row.guid}>
              <td><button type="button" className="daily-metric" aria-haspopup="dialog" onClick={() => setDetail({ kind: "orders", statusGuid: row.guid, label: orderStatusLabels[row.name] ?? row.name })}>{orderStatusLabels[row.name] ?? row.name}</button></td>
              <td><button type="button" className="daily-metric" aria-haspopup="dialog" aria-label={"Замовлення: " + (orderStatusLabels[row.name] ?? row.name)} onClick={() => setDetail({ kind: "orders", statusGuid: row.guid, label: orderStatusLabels[row.name] ?? row.name })}>{row.documents}</button></td>
              <td>{row.constructions}</td>
            </tr>)}</tbody>
            <tfoot><tr><th scope="row">Усього</th><td>{formedOrders.length}</td><td>{formedOrders.reduce((sum, order) => sum + Number(order.constructions || 0), 0)}</td></tr></tfoot>
          </table>
        </section>
        <section className="reconcile-panel daily-movements">
          <h2>Рух заявок за період</h2>
          {movement ? <div className="daily-movement-grid">
            <article><h3>{refusedLabel}</h3>
              <button type="button" className="daily-metric" onClick={() => setDetail({ label: refusedLabel })}>{movement.autoRefused.orders} замовлень · {movement.autoRefused.orderConstructions} конструкцій</button>
              <p>{movement.autoRefused.applications} пов’язаних заявок · {movement.autoRefused.applicationConstructions} конструкцій у заявках</p>
              {movement.autoRefused.reasons.map(reason => <p key={reason.name}>{reason.name}: {reason.orders}</p>)}
            </article>
            <article><h3>{overnightLabel}</h3>
              <button type="button" className="daily-metric" onClick={() => setDetail({ label: overnightLabel })}>{movement.overnight.applications} заявок · {movement.overnight.applicationConstructions} конструкцій</button>
              <p>{movement.overnight.orders} замовлень · {movement.overnight.orderConstructions} конструкцій у замовленнях</p>
            </article>
            <article><h3>{pendingLabel}</h3>
              <button type="button" className="daily-metric" onClick={() => setDetail({ label: pendingLabel })}>{movement.previousDayPending.applications} заявок · {movement.previousDayPending.applicationConstructions} конструкцій</button>
              {!!report.previousDayPendingApplications?.length && <ul className="daily-carryover-list">{report.previousDayPendingApplications.map(app => <li key={app.guid}><strong>№ {app.number}</strong> · {app.dealer} · {app.constructions} констр.</li>)}</ul>}
            </article>
          </div> : <p role="status">Оновіть звіт, щоб завантажити рух заявок.</p>}

        </section>
        <section className="reconcile-panel daily-screen-status">
          <h2>Розбіжності в конструкціях · {mismatches.length}</h2>
          {mismatches.length ? <div className="reconcile-scroll"><table>
            <thead><tr><th>Дилер</th><th>№ заявки</th><th>У заявці</th><th>У замовленнях</th><th>Різниця (замовлення − заявка)</th><th>Пов’язані замовлення</th></tr></thead>
            <tbody>{mismatches.map(app => <tr key={app.guid}>
              <td>{app.dealer}</td><td>{app.number}</td><td>{app.constructions}</td><td>{app.orderConstructions}</td>
              <td className="reconcile-quantity-mismatch">{app.orderConstructions - app.constructions}</td>
              <td>{app.orders.map(order => order.number).join(', ')}</td>
            </tr>)}</tbody>
          </table></div> : <p>Розбіжностей серед заявок із замовленнями немає.</p>}
        </section>

      </>}
      {report && <div className="daily-print-details">
        <section className="daily-print-flow" aria-label="Розподіл заявок">
          <div className="daily-print-root"><strong>{totals.applications}</strong> заявок · <strong>{totals.applicationConstructions}</strong> конструкцій</div>
          <div className="daily-print-branches">
            <div className="daily-print-pending-group">
              <section className="daily-print-new">
                <h3>К-сть неоформлених заявок</h3>
                <p><strong>{newApplications.applications}</strong> заявок · <strong>{newApplications.constructions}</strong> конструкцій · <strong>{newApplications.dealers}</strong> дилерів</p>
              </section>
              <section className="daily-print-new daily-print-processing">
                <h3>Заявки в обробці</h3>
                <p><strong>{processingApplications.applications}</strong> заявок · <strong>{processingApplications.constructions}</strong> конструкцій · <strong>{processingApplications.dealers}</strong> дилерів</p>
              </section>
            </div>
            <section className="daily-print-formed">
              <h3>Заявки із замовленнями</h3>
              <p><strong>{totals.applicationsWithOrders}</strong> заявок · <strong>{totals.applicationConstructions - newApplicationConstructions}</strong> конструкцій у заявках</p>
              <p><strong>{formedOrders.length}</strong> замовлень · <strong>{formedOrders.reduce((sum, order) => sum + Number(order.constructions || 0), 0)}</strong> конструкцій</p>
              <section className="daily-print-chart">
                <h4>Оформлені замовлення за статусами</h4>
                {[...submissions.formedOrderStatuses].sort((a, b) => (b.documents ?? 0) - (a.documents ?? 0)).map(row => <div key={row.guid}>
                  <span>{orderStatusLabels[row.name] ?? row.name}</span>
                  <span className="daily-print-bar" aria-hidden="true"><i style={{ width: 100 * (row.documents ?? 0) / Math.max(1, ...submissions.formedOrderStatuses.map(status => status.documents ?? 0)) + "%" }} /></span>
                  <span>{row.documents ?? 0} зам. · {row.constructions ?? 0} констр.</span>
                </div>)}
              </section>
            </section>
          </div>
        </section>

      </div>}
      {report && <>


      </>}
    </main>
  );
}




