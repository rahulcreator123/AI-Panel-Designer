import Resolver from '@forge/resolver';
import api, { route } from '@forge/api';
const resolver = new Resolver();

resolver.define('fetchIssueContext', async (req) => {
  const key = req?.context?.extension?.issue?.key;
  if (!key) return null;

  const fields = 'summary,description,issuetype,status,assignee,labels,project';
  const res = await api.asUser().requestJira(
    route`/rest/api/3/issue/${key}?fields=${fields}`,
  );
  const data = await res.json();
  return {
    key,
    summary: data.fields?.summary || '',
    description: data.fields?.description || '',
    issueType: data.fields?.issuetype?.name || '',
    status: data.fields?.status?.name || '',
    assignee: data.fields?.assignee?.displayName || '',
    labels: Array.isArray(data.fields?.labels) ? data.fields.labels.slice(0, 20) : [],
    project: data.fields?.project?.name || '',
  };
});

export const handler = resolver.getDefinitions();
