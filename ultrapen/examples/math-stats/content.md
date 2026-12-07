== 1 Algebra & Calculus
-- Algebra and logarithms
**Quadratic:** $ax^2 + bx + c = 0 \Rightarrow x = \frac{-b \pm \sqrt{b^2 - 4ac}}{2a}$. Discriminant $\Delta = b^2 - 4ac$: two real roots if $\Delta > 0$, a double root if $\Delta = 0$, a complex pair if $\Delta < 0$. **Vieta:** $x_1 + x_2 = -b/a$, $x_1 x_2 = c/a$.

**Exponents:** $a^m a^n = a^{m+n}$, $(a^m)^n = a^{mn}$, $a^{-n} = 1/a^n$, $a^{1/n} = \sqrt[n]{a}$. **Logs:** $\log_b(xy) = \log_b x + \log_b y$, $\log_b(x^k) = k \log_b x$; change of base $\log_b x = \ln x / \ln b$. $\ln$ is base $e \approx 2.718$; $\log_2 1024 = 10$; $\ln 2 \approx 0.693$.
** Sums worth knowing
$$ \sum_{i=1}^{n} i = \frac{n(n+1)}{2}, \qquad \sum_{i=1}^{n} i^2 = \frac{n(n+1)(2n+1)}{6}
$$ \sum_{k=0}^{n} r^k = \frac{1 - r^{n+1}}{1 - r} \quad (r \ne 1)
$$ \sum_{k=0}^{\infty} r^k = \frac{1}{1 - r} \quad (|r| < 1)
**Harmonic:** $H_n = \sum_{k=1}^{n} 1/k \approx \ln n + \gamma$, $\gamma \approx 0.5772$; grows without bound. **Binomial:** $(a + b)^n = \sum_{k=0}^{n} \binom{n}{k} a^k b^{n-k}$ with $\binom{n}{k} = \frac{n!}{k!(n-k)!}$; row sums give $2^n$.
-- Trigonometry
$\sin^2 x + \cos^2 x = 1$, $\tan x = \sin x / \cos x$, $1 + \tan^2 x = \sec^2 x$. **Addition:** $\sin(a \pm b) = \sin a \cos b \pm \cos a \sin b$, $\cos(a \pm b) = \cos a \cos b \mp \sin a \sin b$. **Double angle:** $\sin 2x = 2 \sin x \cos x$, $\cos 2x = \cos^2 x - \sin^2 x = 1 - 2\sin^2 x$. Values at $0, \pi/6, \pi/4, \pi/3, \pi/2$: $\sin = 0, \frac{1}{2}, \frac{\sqrt{2}}{2}, \frac{\sqrt{3}}{2}, 1$ and cosine in reverse order. **Law of cosines:** $c^2 = a^2 + b^2 - 2ab \cos C$.
** Complex numbers
$z = a + bi = r e^{i\theta}$ with $r = |z| = \sqrt{a^2 + b^2}$ and $\theta = \arg z$. Conjugate $\bar{z} = a - bi$, $z \bar{z} = |z|^2$. Multiplying multiplies moduli and adds angles; **De Moivre:** $(\cos\theta + i \sin\theta)^n = \cos n\theta + i \sin n\theta$. The n-th roots of unity are $e^{2\pi i k/n}$, $k = 0, \ldots, n - 1$.
-- Limits and continuity
$\lim_{x \to a} f(x) = L$: for every $\varepsilon > 0$ there is a $\delta > 0$ with $0 < |x - a| < \delta \Rightarrow |f(x) - L| < \varepsilon$. Continuous at a: the limit exists and equals $f(a)$.
$$ \lim_{x \to 0} \frac{\sin x}{x} = 1, \qquad \lim_{n \to \infty} (1 + 1/n)^n = e
**L'Hopital:** for $0/0$ or $\infty/\infty$ forms, $\lim f/g = \lim f'/g'$ when the right side exists. Growth: for any $p > 0$ and all large n, $\log n < n^p < 2^n < n! < n^n$.
-- Derivatives
Definition: $f'(x) = \lim_{h \to 0} \frac{f(x + h) - f(x)}{h}$.
* **Product:** $(fg)' = f'g + fg'$. **Quotient:** $(f/g)' = (f'g - fg')/g^2$.
* **Chain:** $(f \circ g)'(x) = f'(g(x))\, g'(x)$.
* $(x^n)' = n x^{n-1}$, $(e^x)' = e^x$, $(\ln x)' = 1/x$, $(a^x)' = a^x \ln a$, $(\sin x)' = \cos x$, $(\cos x)' = -\sin x$.

**Critical points:** $f'(x) = 0$; then $f'' > 0$ is a local min, $f'' < 0$ a local max, $f'' = 0$ inconclusive. For $f : \mathbb{R}^n \to \mathbb{R}$: gradient $\nabla f = (\partial f/\partial x_1, \ldots, \partial f/\partial x_n)$ points uphill; Hessian $H_{ij} = \partial^2 f / \partial x_i \partial x_j$.
-- Integrals
**FTC:** $\frac{d}{dx}\int_a^x f(t)\,dt = f(x)$ and $\int_a^b f(x)\,dx = F(b) - F(a)$ for any $F' = f$. **By parts:** $\int u\,dv = uv - \int v\,du$. **Substitution:** $\int f(g(x))\, g'(x)\,dx = \int f(u)\,du$.
$$ \int x^n\,dx = \frac{x^{n+1}}{n+1} + C \quad (n \ne -1)
$$ \int \frac{dx}{x} = \ln|x| + C, \qquad \int e^{ax} dx = \frac{e^{ax}}{a} + C
$$ \int_{-\infty}^{\infty} e^{-x^2} dx = \sqrt{\pi}, \qquad \int_0^{\infty} x^n e^{-x} dx = n!
-- Convergence of series
**Geometric** $\sum r^k$ converges iff $|r| < 1$. **p-series** $\sum 1/n^p$ converges iff $p > 1$. **Ratio test:** $L = \lim_{n \to \infty} |a_{n+1}/a_n|$; converges if $L < 1$, diverges if $L > 1$, no verdict at $L = 1$. **Comparison:** $0 \le a_n \le b_n$ and $\sum b_n$ converges $\Rightarrow$ $\sum a_n$ converges. Alternating series with terms decreasing to 0 converge; the error is below the first omitted term.
-- Taylor series
$$ f(x) = \sum_{n=0}^{\infty} \frac{f^{(n)}(a)}{n!} (x - a)^n
$e^x = 1 + x + x^2/2! + x^3/3! + \cdots$; $\ln(1 + x) = x - x^2/2 + x^3/3 - \cdots$ for $-1 < x \le 1$; $\sin x = x - x^3/3! + x^5/5! - \cdots$; $\cos x = 1 - x^2/2! + x^4/4! - \cdots$. **Euler:** $e^{i\omega t} = \cos(\omega t) + i \sin(\omega t)$, so $e^{i\pi} + 1 = 0$. Small x: $(1 + x)^\alpha \approx 1 + \alpha x$.
== 2 Linear Algebra
-- Vectors and norms
$x \cdot y = x^T y = \sum_i x_i y_i = \|x\| \|y\| \cos\theta$. Norms: $\|x\|_1 = \sum_i |x_i|$, $\|x\|_2 = \sqrt{x^T x}$, $\|x\|_\infty = \max_i |x_i|$. **Cauchy-Schwarz:** $|x^T y| \le \|x\|_2 \|y\|_2$. **Triangle:** $\|x + y\| \le \|x\| + \|y\|$. Projection of y onto x: $\frac{x^T y}{x^T x}\, x$. Orthogonal: $x^T y = 0$.
-- Matrices
$(AB)_{ij} = \sum_k A_{ik} B_{kj}$; in general $AB \ne BA$. $(AB)^T = B^T A^T$, $(AB)^{-1} = B^{-1} A^{-1}$, $\text{tr}(AB) = \text{tr}(BA)$. **Rank:** number of linearly independent columns; for $A \in \mathbb{R}^{m \times n}$, $\text{rank}(A) + \dim \text{null}(A) = n$.
$$ A = \begin{pmatrix} a & b \\ c & d \end{pmatrix}, \quad A^{-1} = \frac{1}{ad - bc} \begin{pmatrix} d & -b \\ -c & a \end{pmatrix}
**Invertible** square A $\iff \det A \ne 0 \iff$ full rank $\iff$ $Ax = 0$ only for $x = 0$ $\iff$ no zero eigenvalue.
-- Determinants
$\det(AB) = \det A \det B$, $\det A^T = \det A$, $\det(cA) = c^n \det A$, $\det A^{-1} = 1/\det A$. Triangular: $\det A = \prod_{i=1}^{n} a_{ii}$. Swapping two rows flips the sign; adding a multiple of one row to another changes nothing. $|\det A|$ is the volume factor of $x \mapsto Ax$.
-- Eigenvalues
$Av = \lambda v$ with $v \ne 0$; each $\lambda$ solves $\det(A - \lambda I) = 0$. $\sum_i \lambda_i = \text{tr} A$, $\prod_i \lambda_i = \det A$. **Symmetric** $A = A^T$: real eigenvalues, orthonormal eigenvectors, $A = Q \Lambda Q^T$. **Positive definite:** $x^T A x > 0$ for all $x \ne 0$ $\iff$ all $\lambda_i > 0$. Diagonalizable $A = P D P^{-1}$ gives $A^k = P D^k P^{-1}$.
-- Linear systems
Gaussian elimination costs about $\frac{2}{3} n^3$ operations; $A = LU$ (with row swaps $PA = LU$) then solves each new right-hand side in $O(n^2)$. Symmetric positive definite: Cholesky $A = L L^T$, half the work. **Condition number** $\kappa(A) = \|A\| \|A^{-1}\| = \sigma_{\max}/\sigma_{\min}$: expect to lose about $\log_{10} \kappa$ correct digits. Orthogonal Q has $\kappa = 1$ and $Q^{-1} = Q^T$.
-- SVD and least squares
Any $A \in \mathbb{R}^{m \times n}$: $A = U \Sigma V^T$ with U, V orthogonal and $\sigma_1 \ge \sigma_2 \ge \cdots \ge 0$. $\|A\|_2 = \sigma_1$; the best rank-k approximation keeps the k largest $\sigma_i$ (Eckart-Young).

**Least squares:** $\min_x \|Ax - b\|_2^2$. Normal equations $A^T A \hat{x} = A^T b$, so $\hat{x} = (A^T A)^{-1} A^T b$ for full column rank. The residual $b - A\hat{x}$ is orthogonal to every column of A. In code: `np.linalg.lstsq(A, b)`; solve, do not form the inverse.
== 3 Probability
-- Rules
$0 \le P(A) \le 1$, $P(\Omega) = 1$, disjoint events add. $P(A^c) = 1 - P(A)$, $P(A \cup B) = P(A) + P(B) - P(A \cap B)$. **Conditional:** $P(A \mid B) = P(A \cap B)/P(B)$ for $P(B) > 0$. **Independent:** $P(A \cap B) = P(A) P(B)$; for many events every subfamily must factor.
** Total probability and Bayes
For a partition $B_1, \ldots, B_k$: $P(A) = \sum_i P(A \mid B_i) P(B_i)$ and
$$ P(B_j \mid A) = \frac{P(A \mid B_j)\, P(B_j)}{\sum_{i=1}^{k} P(A \mid B_i)\, P(B_i)}
Test with sensitivity 0.99, false-positive rate 0.05, prevalence 0.01:
$$ P(\text{ill} \mid +) = \frac{0.99 \cdot 0.01}{0.99 \cdot 0.01 + 0.05 \cdot 0.99} \approx 0.17
Rare conditions make most positives false: the base rate matters.
** Counting
Ordered choices of k from n: $n!/(n - k)!$; unordered: $\binom{n}{k}$; unordered with repetition: $\binom{n + k - 1}{k}$. With 23 people a shared birthday has probability $\approx 0.507$.
-- Joint distributions
Marginal $p_X(x) = \sum_y p(x, y)$; conditional $p(y \mid x) = p(x, y)/p_X(x)$. **Tower rule:** $E[X] = E\big[E[X \mid Y]\big]$. **Total variance:** $\text{Var}(X) = E[\text{Var}(X \mid Y)] + \text{Var}(E[X \mid Y])$. Independent $X, Y$: $p(x, y) = p_X(x)\, p_Y(y)$, and then $E[XY] = E[X] E[Y]$.
-- Random variables
**Expectation:** $E[X] = \sum_x x\, p(x)$ or $\int x f(x)\,dx$; always linear: $E[aX + bY] = aE[X] + bE[Y]$. **Variance:** $\text{Var}(X) = E[(X - \mu)^2] = E[X^2] - (E[X])^2$, $\text{Var}(aX + b) = a^2 \text{Var}(X)$. **Covariance:** $\text{Cov}(X, Y) = E[XY] - E[X] E[Y]$ and $\text{Var}(X + Y) = \text{Var} X + \text{Var} Y + 2\, \text{Cov}(X, Y)$. **Correlation** $\rho = \text{Cov}(X, Y)/(\sigma_X \sigma_Y) \in [-1, 1]$: independence implies $\rho = 0$, not the other way round.
-- Common distributions
* **Bernoulli:** success p; mean $p$, variance $p(1 - p)$.
* **Binomial:** n trials, $P(k) = \binom{n}{k} p^k (1 - p)^{n-k}$; mean $np$, variance $np(1 - p)$.
* **Geometric:** trials up to the first success, $P(k) = (1 - p)^{k-1} p$; mean $1/p$.
* **Poisson:** rate $\lambda$, $P(k) = e^{-\lambda} \lambda^k / k!$; mean = variance = $\lambda$.
* **Uniform** on $[a, b]$: mean $(a + b)/2$, variance $(b - a)^2/12$.
* **Exponential:** rate $\lambda$, $f(x) = \lambda e^{-\lambda x}$ for $x \ge 0$; mean $1/\lambda$; memoryless.
* **Normal:** $f(x) = \frac{1}{\sigma\sqrt{2\pi}} e^{-(x - \mu)^2/(2\sigma^2)}$.
-- The normal distribution
Standardize: $Z = (X - \mu)/\sigma \sim N(0, 1)$. Independent normals add: means add and variances add. Quantiles: $z_{0.95} = 1.645$, $z_{0.975} = 1.96$, $z_{0.995} = 2.576$.
[fig normal_68_95.png 0.9 trim=0]
-- Limit theorems
**Markov:** $P(X \ge a) \le E[X]/a$ for $X \ge 0$, $a > 0$. **Chebyshev:** $P(|X - \mu| \ge k\sigma) \le 1/k^2$. **Law of large numbers:** the sample mean $\bar{X}_n \to \mu$. **CLT:** for i.i.d. $X_i$ with mean $\mu$ and variance $\sigma^2$,
$$ \frac{\bar{X}_n - \mu}{\sigma / \sqrt{n}} \to N(0, 1) \quad \text{as } n \to \infty.
-- Markov chains
States with transition matrix P, $P_{ij} = P(X_{t+1} = j \mid X_t = i)$, rows summing to 1; t-step probabilities are $P^t$. A **stationary** distribution solves $\pi = \pi P$ with $\sum_i \pi_i = 1$. Irreducible and aperiodic on finitely many states: unique $\pi$, and $P(X_t = j) \to \pi_j$ from any start. **Detailed balance** $\pi_i P_{ij} = \pi_j P_{ji}$ implies stationarity.
== 4 Statistics
-- Estimation
Sample mean $\bar{x} = \frac{1}{n} \sum_i x_i$; sample variance $s^2 = \frac{1}{n - 1} \sum_i (x_i - \bar{x})^2$ (unbiased). Standard error of the mean: $\sigma/\sqrt{n}$. **Bias** $= E[\hat{\theta}] - \theta$; $\text{MSE} = \text{Var}(\hat{\theta}) + \text{bias}^2$.

**Maximum likelihood:** maximize the log-likelihood rather than the product of densities:
$$ \hat{\theta}_{\text{MLE}} = \argmax_{\theta} \sum_{i=1}^{n} \log f(x_i; \theta)
Bernoulli: $\hat{p} = \bar{x}$. Normal: $\hat{\mu} = \bar{x}$ and $\hat{\sigma}^2 = \frac{1}{n} \sum_i (x_i - \bar{x})^2$, which is biased low.
-- Confidence intervals
Known $\sigma$: $\bar{x} \pm z_{\alpha/2}\, \sigma/\sqrt{n}$. Unknown $\sigma$, small n: $\bar{x} \pm t_{n-1, \alpha/2}\, s/\sqrt{n}$. Proportion: $\hat{p} \pm z_{\alpha/2} \sqrt{\hat{p}(1 - \hat{p})/n}$. A 95% interval comes from a procedure that covers the true value in 95% of repeated samples; one computed interval either covers it or not. The margin shrinks like $1/\sqrt{n}$: four times the data halves it.
-- Hypothesis tests
1. State $H_0$ and $H_1$; choose the level $\alpha$, often 0.05.
2. Compute a statistic, e.g. $z = \frac{\bar{x} - \mu_0}{\sigma/\sqrt{n}}$ or $t = \frac{\bar{x} - \mu_0}{s/\sqrt{n}}$.
3. p-value: the probability under $H_0$ of a statistic at least as extreme as the one observed.
4. Reject $H_0$ if $p \le \alpha$; otherwise fail to reject it (this is not "accept").

**Type I error:** rejecting a true $H_0$ (rate $\alpha$). **Type II:** keeping a false $H_0$ (rate $\beta$); power $= 1 - \beta$. A two-sided test at level 0.05 rejects exactly when the 95% interval excludes $\mu_0$. Testing m hypotheses: Bonferroni uses $\alpha/m$ for each.
** Chi-square
Goodness of fit and independence tables: $\chi^2 = \sum (O - E)^2/E$ over cells; degrees of freedom $k - 1$, or $(r - 1)(c - 1)$ for a table. Needs expected counts of about 5 or more.
-- Linear regression
Model $y = X\beta + \varepsilon$ with $E[\varepsilon] = 0$. Least squares: $\hat{\beta} = (X^T X)^{-1} X^T y$. One predictor:
$$ \hat{\beta}_1 = \frac{\sum_i (x_i - \bar{x})(y_i - \bar{y})}{\sum_i (x_i - \bar{x})^2} = r\, \frac{s_y}{s_x}
and $\hat{\beta}_0 = \bar{y} - \hat{\beta}_1 \bar{x}$. $R^2 = 1 - \text{SS}_{\text{res}} / \text{SS}_{\text{tot}}$ is the share of variance explained; adding a predictor never lowers it. Correlation is not causation. Check the residual plot for curvature and changing spread.
-- Resampling
**Bootstrap:** draw n points with replacement from the data, recompute the statistic, repeat B times (say 2000); the spread of the copies estimates its standard error, and their 2.5% and 97.5% quantiles give a rough 95% interval. **Cross-validation:** split into k folds, train on $k - 1$, test on the rest, average the k errors; choose settings by this error, never by the training error.
== 5 Optimization
-- Convexity
f is **convex** if $f(\lambda x + (1 - \lambda) y) \le \lambda f(x) + (1 - \lambda) f(y)$ for all $\lambda \in [0, 1]$. Twice differentiable: convex $\iff$ the Hessian is positive semidefinite everywhere. Every local minimum of a convex function is global; strictly convex means at most one minimizer. **Jensen:** $f(E[X]) \le E[f(X)]$ for convex f. Convex: $x^2$, $e^x$, $|x|$, every norm, $-\log x$; sums and pointwise maxima of convex functions stay convex.
-- Gradient descent
$$ x_{k+1} = x_k - \eta\, \nabla f(x_k)
Step size $\eta$: too small is slow, too large diverges. For convex f with L-Lipschitz gradient, $\eta \le 1/L$ guarantees descent and an error of $O(1/k)$ after k steps. On an elongated bowl the steps zig-zag across the valley:
[fig gradient_descent.png 0.85 crop=170,130,1130,545]
**Momentum** averages past gradients and damps the zig-zag. **SGD** uses the gradient of a random mini-batch: unbiased but noisy. Scaling the features makes the contours rounder.
-- Newton's method
Root finding: $x_{k+1} = x_k - f(x_k)/f'(x_k)$, quadratic convergence near a simple root. Minimizing: $x_{k+1} = x_k - H^{-1} \nabla f(x_k)$. **Example** $\sqrt{2}$: $x_{k+1} = \frac{1}{2}(x_k + 2/x_k)$ from $x_0 = 1$ gives 1.5, 1.41667, 1.414216.
-- Linear programming
Maximize $c^T x$ subject to $Ax \le b$, $x \ge 0$. The feasible set is a convex polyhedron; if an optimum exists, one is at a vertex. **Duality:** minimize $b^T y$ subject to $A^T y \ge c$, $y \ge 0$; every feasible pair gives $c^T x \le b^T y$, with equality at the optimum. The simplex method walks along edges; interior-point methods run in polynomial time.
-- Constrained problems
**Lagrange:** minimize $f(x)$ subject to $g(x) = 0$:
$$ \mathcal{L}(x, \lambda) = f(x) + \lambda\, g(x), \qquad \nabla_x \mathcal{L} = 0, \quad g(x) = 0
**KKT** for $g_i(x) \le 0$: stationarity $\nabla f + \sum_i \mu_i \nabla g_i = 0$; feasibility; $\mu_i \ge 0$; complementary slackness $\mu_i\, g_i(x) = 0$. For a convex problem with a strictly feasible point, KKT is necessary and sufficient. **Example:** maximize $xy$ with $x + y = 10$: $y = \lambda$, $x = \lambda$, so $x = y = 5$ and the maximum is 25.
== 6 Algorithms & Numbers
-- Complexity
$O$ upper bound, $\Omega$ lower bound, $\Theta$ both: $O(1) \subset O(\log n) \subset O(n) \subset O(n \log n) \subset O(n^2) \subset O(2^n)$. Comparison sorting needs $\Omega(n \log n)$ comparisons; binary search on sorted data takes $O(\log n)$. **Master theorem** for $T(n) = a\, T(n/b) + \Theta(n^d)$:
$$ T(n) = \begin{cases} \Theta(n^d), & d > \log_b a, \\ \Theta(n^d \log n), & d = \log_b a, \\ \Theta(n^{\log_b a}), & d < \log_b a. \end{cases}
Merge sort: $a = b = 2$, $d = 1$, so $\Theta(n \log n)$.
-- Sorting at a glance
Merge sort: $\Theta(n \log n)$ always, stable, $O(n)$ extra memory. \\
Quicksort: $\Theta(n \log n)$ expected, $\Theta(n^2)$ worst, in place. \\
Heapsort: $\Theta(n \log n)$ worst, in place, not stable. \\
Counting sort: $\Theta(n + k)$ for integer keys below k.
-- Floating point
Double precision: 53-bit significand, machine epsilon $\epsilon \approx 2.2 \times 10^{-16}$; `0.1 + 0.2 == 0.3` is False. Subtracting nearly equal numbers loses digits; add small terms first; compare with a tolerance, $|a - b| \le \epsilon \max(|a|, |b|)$. Use `log1p` and `expm1`, and log-sum-exp with $m = \max_i x_i$:
$$ \log \sum_i e^{x_i} = m + \log \sum_i e^{x_i - m}
-- Information
**Entropy** $H(X) = -\sum_x p(x) \log_2 p(x)$ bits; $0 \le H \le \log_2 |X|$, with the maximum for the uniform distribution. A fair coin: 1 bit. **Cross-entropy** $H(p, q) = -\sum_x p(x) \log q(x)$. **KL divergence** $D(p \| q) = \sum_x p(x) \log \frac{p(x)}{q(x)} \ge 0$, zero only if $p = q$; not symmetric. **Mutual information** $I(X; Y) = H(X) - H(X \mid Y) \ge 0$.
-- Useful numbers
$\pi \approx 3.14159$, $e \approx 2.71828$, $\sqrt{2} \approx 1.41421$, $\ln 10 \approx 2.30259$, $2^{10} = 1024$, $2^{20} \approx 10^6$, $2^{32} \approx 4.29 \times 10^9$. Golden ratio $\varphi = (1 + \sqrt{5})/2 \approx 1.618$; Fibonacci $F_n \approx \varphi^n / \sqrt{5}$. Product rule for independent trials: $P(\text{all } n) = \prod_{i=1}^{n} p_i$.

[[#d01c1c|Check units and orders of magnitude before trusting a result.]]
