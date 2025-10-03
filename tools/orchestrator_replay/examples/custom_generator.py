"""
Example custom generator for demonstration purposes.

This shows how to create a custom generator that can be used with:
orch-replay run custom task_123 examples/custom_generator.py MLTrainingGenerator
"""

from typing import Any, Dict, Generator

from tools.orchestrator_replay.generators.base import (
    ExecutionContext,
    ExecutionGenerator,
    ExecutionStep,
)


class MLTrainingGenerator(ExecutionGenerator):
    """Example generator that simulates a machine learning training workflow."""

    def __init__(
        self, dataset_size: int = 1000, epochs: int = 5, learning_rate: float = 0.01
    ):
        """Initialize the ML training generator.

        Args:
            dataset_size: Size of the simulated dataset
            epochs: Number of training epochs
            learning_rate: Learning rate for training
        """
        self.dataset_size = dataset_size
        self.epochs = epochs
        self.learning_rate = learning_rate
        self.current_epoch = 0

    def on_start(self, context: ExecutionContext) -> None:
        """Called when execution starts."""
        print(f"🚀 Starting ML training simulation with {self.epochs} epochs")
        print(f"📊 Dataset size: {self.dataset_size}")
        print(f"🎯 Learning rate: {self.learning_rate}")

    def generate_steps(
        self, context: ExecutionContext
    ) -> Generator[ExecutionStep, Dict[str, Any], None]:
        """Generate execution steps for ML training simulation."""

        # Step 1: Import libraries and setup
        step1_code = """
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report
import matplotlib.pyplot as plt

print("📦 Libraries imported successfully!")
"""

        result = yield ExecutionStep(
            content=step1_code,
            step_id="import_libraries",
            metadata={"step_type": "setup", "description": "Import required libraries"},
        )

        # Step 2: Generate synthetic dataset
        step2_code = f"""
# Generate synthetic dataset
np.random.seed(42)
n_samples = {self.dataset_size}
n_features = 10

# Create features
X = np.random.randn(n_samples, n_features)
# Create target (binary classification)
y = (X[:, 0] + X[:, 1] + np.random.randn(n_samples) * 0.1) > 0
y = y.astype(int)

print(f"📊 Generated dataset with {{n_samples}} samples and {{n_features}} features")
print(f"🎯 Target distribution: {{np.bincount(y)}}")

# Split the data
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2, random_state=42, stratify=y
)

print(f"✅ Data split - Train: {{len(X_train)}}, Test: {{len(X_test)}}")
"""

        result = yield ExecutionStep(
            content=step2_code,
            step_id="generate_dataset",
            metadata={
                "step_type": "data_prep",
                "description": "Generate synthetic dataset",
            },
        )

        # Step 3: Train model with progress tracking
        for epoch in range(self.epochs):
            self.current_epoch = epoch + 1

            step_code = f"""
# Training epoch {self.current_epoch}/{self.epochs}
print(f"🔄 Epoch {self.current_epoch}/{self.epochs}")

# Create and train model (simulating iterative training)
model = LogisticRegression(random_state=42, max_iter=100)
model.fit(X_train, y_train)

# Make predictions
y_pred_train = model.predict(X_train)
y_pred_test = model.predict(X_test)

# Calculate metrics
train_accuracy = accuracy_score(y_train, y_pred_train)
test_accuracy = accuracy_score(y_test, y_pred_test)

print(f"📈 Epoch {self.current_epoch} Results:")
print(f"   Train Accuracy: {{train_accuracy:.4f}}")
print(f"   Test Accuracy:  {{test_accuracy:.4f}}")

# Store results for plotting
if 'training_history' not in locals():
    training_history = {{'epochs': [], 'train_acc': [], 'test_acc': []}}

training_history['epochs'].append({self.current_epoch})
training_history['train_acc'].append(train_accuracy)
training_history['test_acc'].append(test_accuracy)
"""

            result = yield ExecutionStep(
                content=step_code,
                step_id=f"train_epoch_{self.current_epoch}",
                metadata={
                    "step_type": "training",
                    "epoch": self.current_epoch,
                    "description": f"Training epoch {self.current_epoch}",
                },
            )

            # Check if we should stop early based on results
            if result and result.get("test_accuracy", 0) > 0.95:
                print("🎉 Early stopping: achieved 95% test accuracy!")
                break

        # Step 4: Final evaluation and visualization
        final_code = """
# Final model evaluation
print("\\n🎯 Final Model Evaluation:")
print("=" * 50)

# Detailed classification report
print("📊 Classification Report:")
print(classification_report(y_test, y_pred_test))

# Plot training history
plt.figure(figsize=(10, 6))
plt.plot(training_history['epochs'], training_history['train_acc'], 'b-', label='Train Accuracy', linewidth=2)
plt.plot(training_history['epochs'], training_history['test_acc'], 'r-', label='Test Accuracy', linewidth=2)
plt.xlabel('Epoch')
plt.ylabel('Accuracy')
plt.title('Training Progress')
plt.legend()
plt.grid(True, alpha=0.3)
plt.show()

# Feature importance (coefficients)
feature_importance = np.abs(model.coef_[0])
plt.figure(figsize=(8, 6))
plt.bar(range(len(feature_importance)), feature_importance)
plt.xlabel('Feature Index')
plt.ylabel('Absolute Coefficient Value')
plt.title('Feature Importance')
plt.show()

print("✅ Training completed successfully!")
"""

        result = yield ExecutionStep(
            content=final_code,
            step_id="final_evaluation",
            metadata={
                "step_type": "evaluation",
                "description": "Final model evaluation",
            },
        )

    def on_finish(self, context: ExecutionContext, success: bool) -> None:
        """Called when execution finishes."""
        if success:
            print(
                f"🎉 ML training completed successfully after {self.current_epoch} epochs!"
            )
        else:
            print(f"❌ ML training failed at epoch {self.current_epoch}")

    def should_stop_early(
        self, context: ExecutionContext, result: Dict[str, Any]
    ) -> bool:
        """Check if we should stop early based on results."""
        # Stop if we've achieved very high accuracy
        return result.get("test_accuracy", 0) > 0.98


class SimpleDataAnalysisGenerator(ExecutionGenerator):
    """A simpler generator for basic data analysis."""

    def __init__(self, data_points: int = 100):
        self.data_points = data_points

    def on_start(self, context: ExecutionContext) -> None:
        print(f"📊 Starting data analysis with {self.data_points} data points")

    def generate_steps(
        self, context: ExecutionContext
    ) -> Generator[ExecutionStep, Dict[str, Any], None]:
        # Generate data
        step1 = f"""
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

# Generate sample data
np.random.seed(42)
data = np.random.normal(50, 15, {self.data_points})
df = pd.DataFrame({{'values': data}})

print(f"Generated {{len(df)}} data points")
print(f"Data preview:\\n{{df.head()}}")
"""

        yield ExecutionStep(
            content=step1,
            step_id="generate_data",
            metadata={"step_type": "data_generation"},
        )

        # Analyze data
        step2 = """
# Basic statistics
print("\\n📈 Basic Statistics:")
print(f"Mean: {df['values'].mean():.2f}")
print(f"Median: {df['values'].median():.2f}")
print(f"Std: {df['values'].std():.2f}")
print(f"Min: {df['values'].min():.2f}")
print(f"Max: {df['values'].max():.2f}")

# Create histogram
plt.figure(figsize=(10, 6))
plt.hist(df['values'], bins=20, alpha=0.7, edgecolor='black')
plt.xlabel('Values')
plt.ylabel('Frequency')
plt.title('Data Distribution')
plt.grid(True, alpha=0.3)
plt.show()

print("✅ Analysis complete!")
"""

        yield ExecutionStep(
            content=step2, step_id="analyze_data", metadata={"step_type": "analysis"}
        )

    def on_finish(self, context: ExecutionContext, success: bool) -> None:
        if success:
            print("✅ Data analysis completed successfully!")
        else:
            print("❌ Data analysis failed!")
