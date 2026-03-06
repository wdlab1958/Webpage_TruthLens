# @truthlens/sdk

TruthLens Deepfake Detection SDK for JavaScript/TypeScript.

## Installation

```bash
npm install @truthlens/sdk
```

## Quick Start

```typescript
import { TruthLensClient } from '@truthlens/sdk';

const client = new TruthLensClient({
  baseUrl: 'https://api.truthlens.ai',
  apiKey: 'tl_your_api_key_here',
});

// Analyze a file
const result = await client.analyzeFile('./video.mp4', { mode: 'precise' });
console.log(`Verdict: ${result.verdict} (${result.confidence})`);

// Wait for async result
const final = await client.waitForResult(result.jobId, { timeout: 120000 });

// Generate report
const pdf = await client.generateReport(result.jobId, { language: 'ko' });
fs.writeFileSync('report.pdf', pdf);

// Check quota
const quota = await client.getQuota();
console.log(`Remaining: ${quota.remaining}`);
```

## API

- `analyzeFile(path, options?)` - Upload and analyze a local file
- `analyzeUrl(url, options?)` - Analyze media from URL
- `getStatus(jobId)` - Get analysis status
- `waitForResult(jobId, options?)` - Poll until complete
- `getHistory(params?)` - List analysis history
- `generateReport(jobId, options?)` - Generate PDF/Excel report
- `getQuota()` - Check organization quota
