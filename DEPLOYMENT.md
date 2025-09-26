# Deployment Guide

This guide will help you publish the PostgreSQL Query CLI to PyPI and GitHub.

## Prerequisites

1. **GitHub Repository**: Create a new public repository at `https://github.com/altera-ai/fundamental-ocean`
2. **PyPI Account**: Register at https://pypi.org/ and get an API token
3. **Python Environment**: Python 3.8+ with build tools

## Step 1: Prepare the Repository

1. **Initialize Git Repository**:
   ```bash
   git init
   git add .
   git commit -m "Initial commit: PostgreSQL Query CLI v1.0.0"
   ```

2. **Add GitHub Remote**:
   ```bash
   git remote add origin https://github.com/altera-ai/fundamental-ocean.git
   git branch -M main
   git push -u origin main
   ```

## Step 2: Set Up PyPI Publishing

1. **Add PyPI API Token to GitHub Secrets**:
   - Go to your repository on GitHub
   - Settings → Secrets and variables → Actions
   - Add new secret: `PYPI_API_TOKEN` with your PyPI API token

2. **Test Local Build**:
   ```bash
   pip install build twine
   python -m build
   twine check dist/*
   ```

## Step 3: Create First Release

1. **Tag and Release**:
   ```bash
   git tag v1.0.0
   git push origin v1.0.0
   ```

2. **Create GitHub Release**:
   - Go to GitHub → Releases → Create a new release
   - Tag: `v1.0.0`
   - Title: `Fundamental Ocean v1.0.0`
   - Description: Copy from README features section
   - Publish release

3. **Automatic PyPI Publishing**:
   - GitHub Actions will automatically build and publish to PyPI
   - Check the Actions tab for build status

## Step 4: Verify Installation

Test the published package:
```bash
pip install fundamental-ocean
ocean examples
```

## Step 5: Update Documentation

1. **Update Repository Description**: Set repository description to match setup.py
2. **Add Topics**: Add relevant topics like `postgresql`, `cli`, `database`, `query`
3. **Pin Important Issues**: Create issues for feature requests and known limitations

## File Structure Summary

The following files were created/modified for public release:

### New Files:
- `cli/config.py` - Secure configuration management
- `README.md` - Comprehensive public documentation  
- `LICENSE` - MIT license
- `MANIFEST.in` - Package manifest
- `.gitignore` - Git ignore rules
- `pyproject.toml` - Modern Python packaging
- `.github/workflows/test.yml` - CI testing
- `.github/workflows/publish.yml` - PyPI publishing
- `DEPLOYMENT.md` - This deployment guide

### Modified Files:
- `setup.py` - Updated for public distribution
- `cli/main.py` - Added secure configuration
- `cli/examples.py` - Updated command examples

### Security Changes:
- Removed hardcoded database credentials
- Added environment variable configuration
- Database connection required only for data commands
- Examples command works without database

## Maintenance

### Updating the Package

1. Update version in `setup.py` and `pyproject.toml`
2. Update `CHANGELOG.md` with new features
3. Create new git tag and GitHub release
4. GitHub Actions will handle PyPI publishing

### Monitoring

- Watch GitHub Issues for bug reports
- Monitor PyPI download statistics
- Review GitHub Actions for build failures

## Support Channels

- **Issues**: GitHub Issues for bugs and feature requests
- **Discussions**: GitHub Discussions for questions
- **Documentation**: README.md and inline help

## Success Metrics

Track these metrics to measure adoption:
- PyPI download count
- GitHub stars/forks
- Issue engagement
- Community contributions
