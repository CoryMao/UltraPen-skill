** Problem 1.
Show that $\sum_{k=1}^{n} (2k - 1) = n^2$ for every $n \ge 1$.

** Proof.
By induction on $n$. For $n = 1$ both sides equal 1. Assume the claim holds for $n$. Then
$$ \sum_{k=1}^{n+1} (2k - 1) = n^2 + (2n + 1) = (n + 1)^2,
so it holds for $n + 1$, and by induction for every $n \ge 1$.

** Problem 2.
Find the eigenvalues of $A = \begin{pmatrix} 2 & 1 \\ 1 & 2 \end{pmatrix}$ and an eigenvector for each.

** Solution.
The characteristic polynomial is
$$ \det(A - \lambda I) = (2 - \lambda)^2 - 1 = (\lambda - 1)(\lambda - 3),
so $\lambda_1 = 1$ and $\lambda_2 = 3$. For $\lambda_1 = 1$: $(A - I)v = 0$ gives $v_1 = (1, -1)^T$. For $\lambda_2 = 3$: $v_2 = (1, 1)^T$. Check: $A v_2 = (3, 3)^T = 3 v_2$.

** Problem 3.
A fair die is rolled twice. What is the probability that the sum is 7?

** Solution.
There are $6 \cdot 6 = 36$ equally likely outcomes, and 6 of them sum to 7: $(1,6), (2,5), \dots, (6,1)$. So
$$ P(\text{sum} = 7) = \frac{6}{36} = \frac{1}{6} \approx 0.167.
