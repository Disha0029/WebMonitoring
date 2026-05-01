# Configure Monitored URLs

## Current Status

✅ **Environment Variable Added**: `MONITORED_URLS` in `.env.example`
✅ **main.py Updated**: Now reads from environment variable
✅ **Default Fallback**: Still works if env var not set

## How to Change Monitored URLs

### Option 1: Environment Variable (Recommended)

1. **Copy environment template:**
   ```bash
   cp .env.example .env
   ```

2. **Edit .env file:**
   ```bash
   # Change this line to your desired URLs
   MONITORED_URLS=https://example1.com,https://example2.com,https://example3.com
   ```

3. **Restart nodes** - they will automatically use new URLs

### Option 2: Command Line Arguments

**Single URL:**
```bash
python main.py --port 8005 --node-id node_a --websites https://example.com
```

**Multiple URLs:**
```bash
python main.py --port 8005 --node-id node_a --websites https://example1.com https://example2.com https://example3.com
```

### Option 3: Keep Default (for testing)

If no environment variable or command line arguments are provided, the system uses:
```bash
https://google.com,https://github.com,https://httpbin.org
```

## File Changes Made

### 1. `.env.example`
```diff
- WEBSITES=https://httpbin.org/status/200,https://google.com,https://github.com
+ MONITORED_URLS=https://httpbin.org/status/200,https://google.com,https://github.com
```

### 2. `node_service/main.py`
```diff
- default=['https://google.com', 'https://github.com', 'https://httpbin.org'],
+ default=os.getenv('MONITORED_URLS', 'https://google.com,https://github.com,https://httpbin.org').split(','),
```

## Usage Examples

### Production Setup
```bash
# Set production URLs
echo "MONITORED_URLS=https://your-site1.com,https://your-site2.com" >> .env

# Start all nodes (they will use .env automatically)
python main.py --port 8005 --node-id node_a
python main.py --port 8006 --node-id node_b --peers http://localhost:8005
```

### Development Setup
```bash
# Use command line for quick testing
python main.py --port 8005 --node-id test_node --websites https://httpbin.org/status/200
```

### Docker/Container Setup
```bash
# Environment variable in docker-compose.yml
environment:
  - MONITORED_URLS=https://site1.com,https://site2.com,https://site3.com
```

## Dashboard Integration

The dashboard automatically shows whatever URLs are being monitored by the nodes. No changes needed in dashboard code.

## Testing Different URLs

### Test Sites
- **HTTP Status**: `https://httpbin.org/status/200`
- **Delayed Response**: `https://httpbin.org/delay/2`
- **Real Sites**: `https://google.com`, `https://github.com`

### Invalid Sites (for testing error handling)
- **Non-existent**: `https://thissitedoesnotexist12345.com`
- **Timeout**: `https://httpbin.org/delay/30`

## Verification

To verify URLs are working:

1. **Check node logs:**
   ```bash
   # Look for this message
   INFO - Starting monitoring of X websites: [url1, url2, url3]
   ```

2. **Check dashboard:**
   - Go to "Website Status" tab
   - Verify your URLs appear in monitoring results

3. **Check API directly:**
   ```bash
   curl http://localhost:8005/monitoring/results
   ```

## Priority Order

The system uses this priority:
1. **Command line arguments** (`--websites`)
2. **Environment variable** (`MONITORED_URLS`)
3. **Hardcoded defaults** (fallback)

This allows flexible configuration for different deployment scenarios.
