# Resource Tags Configuration

The Resource Tags display is fully configurable and works with any AWS tag structure.

## Configuration

Create a `.env.local` file in the `frontend/` directory to customize which tags are prioritized and which are hidden:

```bash
# Priority tags - these will be shown first and highlighted
VITE_PRIORITY_TAGS=Name,Environment,Team,Application

# Tags to hide from display (comma-separated)
VITE_HIDDEN_TAGS=aws:cloudformation:stack-name,aws:cloudformation:stack-id
```

## How It Works

1. **Priority Tags**: Tags listed in `VITE_PRIORITY_TAGS` will:
   - Be displayed first (in the order specified)
   - Be visually highlighted with a teal border
   - Remain visible even when the "Show less" button is clicked

2. **Hidden Tags**: Tags listed in `VITE_HIDDEN_TAGS` will be completely hidden from the display

3. **Other Tags**: All remaining tags are displayed alphabetically after priority tags

## Examples

### Minimal Configuration (Just Name)
```bash
VITE_PRIORITY_TAGS=Name
```

### Team-Focused Configuration
```bash
VITE_PRIORITY_TAGS=Team,Owner,CostCenter,Application
VITE_HIDDEN_TAGS=aws:cloudformation:stack-name,aws:cloudformation:stack-id
```

### Environment-Focused Configuration
```bash
VITE_PRIORITY_TAGS=Environment,Stage,DeploymentType
```

### No Priority (All Alphabetically)
```bash
# Leave empty or omit the variable
VITE_PRIORITY_TAGS=
```

## Default Behavior

If no configuration is provided:
- **Priority Tags**: `Name` (common in AWS)
- **Hidden Tags**: AWS CloudFormation internal tags

## Notes

- Changes to `.env.local` require restarting the dev server
- The file `.env.local` is git-ignored by default
- See `.env.example` for a template
