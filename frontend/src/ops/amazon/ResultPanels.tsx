/** Amazon 上架包结果区：只负责渲染，状态与请求留在 AmazonPage。 */

import { Alert, Button, Space, Statistic, Table, Tag, Typography } from 'antd';

const { Text } = Typography;

/** Listing 正文：标题 / 五点 / 描述 / Search Terms / A+ 大纲。 */
export function ListingPanel({ result }: { result: any }) {
  if (!result) {
    return <Text type="secondary">点击「生成上架包」后在这里查看 Listing。</Text>;
  }
  return (
    <div>
      <div className="amz-block">
        <div className="amz-label">标题（{result.listing.title_length} 字符）</div>
        <div className="amz-title">{result.listing.title}</div>
      </div>
      <div className="amz-block">
        <div className="amz-label">五点</div>
        <ol className="amz-bullets">
          {result.listing.bullets.map((bullet: string, index: number) => (
            <li key={index}>{bullet}</li>
          ))}
        </ol>
      </div>
      <div className="amz-block">
        <div className="amz-label">描述</div>
        <p>{result.listing.description}</p>
      </div>
      <div className="amz-block">
        <div className="amz-label">Search Terms（{result.listing.search_terms_bytes} 字节）</div>
        <div className="ops-mono">{result.listing.search_terms || '—'}</div>
      </div>
      <div className="amz-block">
        <div className="amz-label">A+ 大纲</div>
        <ul>
          {result.listing.a_plus_outline.map((item: string) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      </div>
    </div>
  );
}

/** 合规结论：状态标签 + 逐条问题。 */
export function CompliancePanel({ result }: { result: any }) {
  if (!result) return null;
  const { compliance } = result;
  return (
    <div>
      <Space align="center" style={{ marginBottom: 12 }}>
        <Tag color={compliance.status === 'PASS' ? 'green' : compliance.status === 'FAIL' ? 'red' : 'gold'}>
          {compliance.status}
        </Tag>
        <Text type="secondary">
          ERROR {compliance.error_count} · WARNING {compliance.warning_count}
        </Text>
      </Space>
      {compliance.issues.length ? (
        compliance.issues.map((issue: any, index: number) => (
          <Alert
            key={index}
            style={{ marginBottom: 8 }}
            type={issue.level === 'ERROR' ? 'error' : 'warning'}
            showIcon
            message={issue.message}
            description={`${issue.code} · ${issue.field}`}
          />
        ))
      ) : (
        <Alert type="success" showIcon message="没有命中禁词、字符或规格一致性问题" />
      )}
    </div>
  );
}

/** 关键词覆盖：覆盖率 + 未覆盖词。 */
export function KeywordPanel({ result }: { result: any }) {
  if (!result) return null;
  const { keyword_coverage: coverage } = result;
  return (
    <div>
      <Statistic title="关键词覆盖率" value={coverage.coverage * 100} suffix="%" precision={0} />
      <div style={{ marginTop: 12 }}>
        <div className="amz-label">未覆盖</div>
        {coverage.missing.length ? (
          <Space wrap>
            {coverage.missing.map((keyword: string) => (
              <Tag color="gold" key={keyword}>
                {keyword}
              </Tag>
            ))}
          </Space>
        ) : (
          <Text type="secondary">全部覆盖</Text>
        )}
      </div>
    </div>
  );
}

/** 评论归因：差评率 + 痛点分布 + 修补建议。 */
export function ReviewPanel({ result }: { result: any }) {
  if (!result) return null;
  if (result.reviews.status !== 'ok') {
    return <Text type="secondary">没有评论样本；在左侧贴入评论 JSON 后重新生成。</Text>;
  }
  return (
    <div>
      <Space size="large" style={{ marginBottom: 12 }}>
        <Statistic title="评论样本" value={result.reviews.total} />
        <Statistic title="差评率" value={result.reviews.negative_rate * 100} suffix="%" precision={0} />
      </Space>
      {result.reviews.pain_points.map((point: any) => (
        <div className="amz-bar" key={point.label}>
          <span>{point.label}</span>
          <div className="amz-bar-track">
            <div style={{ width: `${Math.round(point.share * 100)}%` }} />
          </div>
          <span className="ops-mono">{point.count}</span>
        </div>
      ))}
      <ul>
        {result.reviews.actions.map((action: string) => (
          <li key={action}>{action}</li>
        ))}
      </ul>
    </div>
  );
}

/** 广告诊断：CTR/CVR/ACOS/ROAS/CPA + 动作建议。 */
export function AdsPanel({ result }: { result: any }) {
  if (!result) return null;
  if (result.ads.status !== 'ok') {
    return (
      <Text type="secondary">缺少广告数据；填 impressions / clicks / orders / spend / sales 后重新生成。</Text>
    );
  }
  return (
    <div>
      <div className="amz-stat-grid">
        <Statistic title="CTR" value={result.ads.ctr * 100} suffix="%" precision={2} />
        <Statistic title="CVR" value={result.ads.cvr * 100} suffix="%" precision={2} />
        <Statistic title="ACOS" value={result.ads.acos * 100} suffix="%" precision={1} />
        <Statistic title="ROAS" value={result.ads.roas} precision={1} />
        <Statistic title="CPA" value={result.ads.cpa} prefix="$" precision={2} />
      </div>
      <ul style={{ marginTop: 12 }}>
        {result.ads.actions.map((action: string) => (
          <li key={action}>{action}</li>
        ))}
      </ul>
    </div>
  );
}

/** 评测指标：结构 / 合规 / 知识引用 / Token。 */
export function EvalPanel({ result }: { result: any }) {
  if (!result) return null;
  return (
    <div className="amz-stat-grid">
      <Statistic title="关键词覆盖" value={result.eval.keyword_coverage * 100} suffix="%" precision={0} />
      <Statistic title="Listing 结构" value={result.eval.listing_structure_pass ? '通过' : '不通过'} />
      <Statistic title="合规" value={result.eval.compliance_pass ? '通过' : '不通过'} />
      <Statistic title="知识引用" value={result.eval.knowledge_hits || 0} />
      <Statistic title="Token 用量" value={result.eval.token_cost || 0} />
    </div>
  );
}

/** 知识库命中：检索 query 与命中的知识片段。 */
export function KnowledgePanel({ result }: { result: any }) {
  if (!result) return null;
  return (
    <div>
      <div className="amz-label">检索 query</div>
      <div className="ops-mono" style={{ marginBottom: 12 }}>
        {result.knowledge?.query || '—'}
      </div>
      {result.knowledge?.hits?.length ? (
        result.knowledge.hits.map((hit: any) => (
          <div className="kb-hit" key={hit.id}>
            <div className="kb-hit-head">
              <strong>{hit.title}</strong>
              <Tag>{hit.category}</Tag>
              <span className="ops-mono">score {hit.score}</span>
            </div>
            <div className="hint">
              {hit.source} · {hit.source_type}
            </div>
            <p>{hit.text}</p>
          </div>
        ))
      ) : (
        <Text type="secondary">没有命中知识库，检查 query 或知识库文件。</Text>
      )}
    </div>
  );
}

/** A/B 对比：推荐结论 + 指标对照 + 切到某一版。 */
export function AbPanel({
  abResult,
  onPick,
}: {
  abResult: any;
  onPick: (result: any) => void;
}) {
  if (!abResult) {
    return (
      <Text type="secondary">
        先点右上角「生成 A/B」，会同时生成两版 Listing 并比较合规、覆盖率和 Token。
      </Text>
    );
  }
  return (
    <div>
      <Alert
        type="success"
        showIcon
        style={{ marginBottom: 12 }}
        message={`推荐 ${abResult.comparison.recommended} 版`}
        description={abResult.comparison.reason}
      />
      <Table
        size="small"
        rowKey="metric"
        pagination={false}
        dataSource={abResult.comparison.rows}
        columns={[
          { title: '指标', dataIndex: 'metric', width: 140 },
          { title: 'A 版', dataIndex: 'a' },
          { title: 'B 版', dataIndex: 'b' },
        ]}
      />
      <Space style={{ marginTop: 12 }}>
        <Button onClick={() => onPick(abResult.a)}>查看 A 版</Button>
        <Button onClick={() => onPick(abResult.b)}>查看 B 版</Button>
      </Space>
    </div>
  );
}
